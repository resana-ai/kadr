import re
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_api.context import Ctx
from kadr_api.errors import ProblemError, conflict, not_found
from kadr_api.models import (
    Activity,
    Application,
    AutomationRun,
    BoardApplicant,
    Candidate,
    CandidateContact,
    CandidateFile,
    CandidateMerge,
    CandidateMessage,
    CustomFieldValue,
    DuplicateSuggestion,
    EarlierApplicant,
    Follow,
    Interview,
    Note,
    Offer,
    PortalToken,
    Referral,
    RetentionHold,
    ReviewRequest,
    SchedulingLink,
    Scorecard,
    ScreeningResult,
    SelfId,
    Stage,
    VoteRow,
)
from kadr_api.services import authz
from kadr_api.services.org import found_in
from kadr_common.ids import new_id
from kadr_common.text import (
    clean_fa,
    compact_key,
    detect_locale,
    normalize_email,
    normalize_fa,
    normalize_phone,
    phonetic_skeleton,
    search_key,
    to_ascii_digits,
    transliterate,
)

UNMERGE_WINDOW = timedelta(days=30)


def reindex(candidate: Candidate, resume_pages: list[str] | None = None) -> None:
    profile = candidate.profile or {}
    skills = " ".join(str(s) for s in profile.get("skills", []))
    titles = " ".join(
        str(e.get("title", "")) for e in profile.get("experience", []) if isinstance(e, dict)
    )
    resume = " ".join(resume_pages or [])[:20000]
    latin = candidate.name_latin or transliterate(candidate.name)
    parts = [
        candidate.name,
        latin,
        candidate.headline or "",
        candidate.city or "",
        skills,
        titles,
        resume,
    ]
    candidate.search_text = search_key(" ".join(parts))[:30000]
    candidate.search_compact = " ".join(compact_key(p) for p in parts if p)[:30000]
    candidate.name_skeleton = phonetic_skeleton(candidate.name)


async def profile_for_view(
    ctx: Ctx, candidate: Candidate, *, anonymous: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    profile = dict(candidate.profile or {})
    sources = {} if anonymous else dict(candidate.field_sources or {})
    if "experience" not in profile and "profile.experience" not in sources:
        return profile, sources
    if anonymous or not await ctx.session.scalar(
        select(Candidate.id).where(
            Candidate.id == candidate.id,
            await authz.candidate_scope(ctx, all_applications=True),
        )
    ):
        profile.pop("experience", None)
        sources.pop("profile.experience", None)
    return profile, sources


async def contacts_of(
    ctx: Ctx, candidate_id: str, *, profile: Candidate | None = None
) -> tuple[list[str], list[str]]:
    rows = (
        await ctx.session.scalars(
            select(CandidateContact)
            .where(CandidateContact.candidate_id == candidate_id)
            .order_by(CandidateContact.is_primary.desc(), CandidateContact.id)
        )
    ).all()
    visible = [
        row
        for row in rows
        if profile is None
        or _unreviewed_contact(profile, row.kind)
        or _eligible_contact(profile, row.kind, row.id)
    ]
    emails = [r.value_normalized for r in visible if r.kind == "email"]
    phones = [r.value_normalized for r in visible if r.kind == "phone"]
    return list(dict.fromkeys(emails)), list(dict.fromkeys(phones))


async def _resolve(ctx: Ctx, candidate_id: str) -> Candidate | None:
    seen = set()
    current = await ctx.session.get(Candidate, candidate_id)
    while current is not None and current.merged_into and current.merged_into not in seen:
        seen.add(current.id)
        current = await ctx.session.get(Candidate, current.merged_into)
    return current


def _unreviewed_scan(candidate: Candidate, kind: str) -> bool:
    record = (candidate.field_sources or {}).get(kind)
    return (
        isinstance(record, dict)
        and record.get("source") == "ocr"
        and bool(record.get("low_confidence"))
    )


def _unreviewed_contact(candidate: Candidate, kind: str) -> bool:
    record = (candidate.field_sources or {}).get(kind)
    return isinstance(record, dict) and bool(record.get("low_confidence"))


def _review_before_linking(candidate: Candidate) -> bool:
    return any(_unreviewed_contact(candidate, field) for field in ("email", "phone"))


def _eligible_contact(candidate: Candidate, kind: str, contact_id: str) -> bool:
    if _unreviewed_contact(candidate, kind):
        return False
    source = (candidate.field_sources or {}).get(kind)
    return (
        not isinstance(source, dict) or source.get("reviewed_contact_id", contact_id) == contact_id
    )


async def delivery_contacts(
    session: AsyncSession, candidate_id: str, *, required: bool = False
) -> tuple[list[str], list[str]]:
    candidate = await session.get(Candidate, candidate_id)
    if candidate is None or candidate.deleted_at or candidate.merged_into:
        if required:
            raise not_found("candidate")
        return [], []
    rows = list(
        await session.scalars(
            select(CandidateContact)
            .where(
                CandidateContact.candidate_id == candidate_id,
                CandidateContact.tenant_id == candidate.tenant_id,
            )
            .order_by(CandidateContact.is_primary.desc(), CandidateContact.id)
        )
    )
    name = (candidate.field_sources or {}).get("name")
    imported = isinstance(name, dict) and name.get("source") == "import"
    allowed = [
        row
        for row in rows
        if not (row.claimed and imported) and _eligible_contact(candidate, row.kind, row.id)
    ]
    if required and not allowed and (_review_before_linking(candidate) or rows):
        raise ProblemError(409, "contact-review-required")
    return (
        [row.value_normalized for row in allowed if row.kind == "email"],
        [row.value_normalized for row in allowed if row.kind == "phone"],
    )


async def review_contact(
    ctx: Ctx, candidate: Candidate, kind: str, value: str, version: int
) -> None:
    if not ctx.principal.is_human or ctx.principal.agent_id:
        raise ProblemError(403, "requires-human")
    await ctx.session.refresh(candidate, with_for_update=True)
    if (
        candidate.version != version
        or candidate.deleted_at
        or candidate.merged_into
        or not _unreviewed_contact(candidate, kind)
    ):
        raise ProblemError(409, "contact-review-stale")
    rows = list(
        await ctx.session.scalars(
            select(CandidateContact)
            .where(CandidateContact.candidate_id == candidate.id, CandidateContact.kind == kind)
            .order_by(CandidateContact.is_primary.desc(), CandidateContact.id)
            .with_for_update()
        )
    )
    if not rows:
        raise ProblemError(409, "contact-review-stale")
    owner = await ctx.session.scalar(
        select(CandidateContact.candidate_id).where(
            CandidateContact.kind == kind,
            CandidateContact.value_normalized == value,
            CandidateContact.claimed.is_(False),
        )
    )
    if owner and owner != candidate.id:
        raise ProblemError(409, "contact-conflict")
    reviewed = next(
        (row for row in rows if row.value_normalized == value and not row.claimed), rows[0]
    )
    reviewed.value_normalized = value
    reviewed.claimed = False
    for row in rows:
        row.is_primary = row.id == reviewed.id
    candidate.field_sources = {
        **candidate.field_sources,
        kind: {
            "source": "manual",
            "confidence": 1.0,
            "by": ctx.principal.sub,
            "reviewed_contact_id": reviewed.id,
        },
    }
    candidate.bump()
    ctx.audit("candidate.contact_reviewed", candidate.id, {"kind": kind})
    await ctx.session.flush()


async def find_by_contacts(ctx: Ctx, emails: list[str], phones: list[str]) -> list[Candidate]:
    conds = []
    if emails:
        conds.append(
            (CandidateContact.kind == "email") & CandidateContact.value_normalized.in_(emails)
        )
    if phones:
        conds.append(
            (CandidateContact.kind == "phone") & CandidateContact.value_normalized.in_(phones)
        )
    if not conds:
        return []
    rows = (
        await ctx.session.execute(
            select(CandidateContact.candidate_id, CandidateContact.kind, CandidateContact.id).where(
                or_(*conds), CandidateContact.claimed.is_(False)
            )
        )
    ).all()
    ordered = sorted(rows, key=lambda r: 0 if r[1] == "phone" else 1)
    found: list[Candidate] = []
    for cand_id, kind, contact_id in ordered:
        cand = await _resolve(ctx, cand_id)
        if (
            cand is not None
            and cand.deleted_at is None
            and cand not in found
            and not _review_before_linking(cand)
            and _eligible_contact(cand, kind, contact_id)
        ):
            found.append(cand)
    return found


async def _same_import_identity(
    ctx: Ctx, candidate: Candidate, name: str, emails: list[str], phones: list[str]
) -> bool:
    if len(emails) != 1 or len(phones) != 1 or not compact_key(name):
        return False
    if compact_key(name) != compact_key(candidate.name):
        return False
    if _review_before_linking(candidate):
        return False
    owned = await ctx.session.execute(
        select(CandidateContact.kind, CandidateContact.id).where(
            CandidateContact.tenant_id == ctx.tenant,
            CandidateContact.candidate_id == candidate.id,
            CandidateContact.claimed.is_(False),
            or_(
                and_(
                    CandidateContact.kind == "email", CandidateContact.value_normalized == emails[0]
                ),
                and_(
                    CandidateContact.kind == "phone", CandidateContact.value_normalized == phones[0]
                ),
            ),
        )
    )
    eligible = {kind for kind, cid in owned if _eligible_contact(candidate, kind, cid)}
    return eligible == {"email", "phone"}


async def upsert_candidate(
    ctx: Ctx,
    *,
    name: str,
    emails: list[str],
    phones: list[str],
    city: str | None = None,
    headline: str | None = None,
    links: list[str] | None = None,
    resana_user_id: str | None = None,
    source: str = "form",
    entered_by_applicant: bool = False,
    extracted_contacts: bool = False,
    image_contacts: bool = False,
    phone_from_layout: bool = False,
    email_from_layout: bool = False,
) -> tuple[Candidate, bool]:
    norm_emails = sorted({e for e in (normalize_email(x) for x in emails if x) if e})
    norm_phones = sorted({p for p in (normalize_phone(x) for x in phones if x) if p})
    if entered_by_applicant:
        matches = await _of_account(ctx, resana_user_id)
    else:
        matches = await find_by_contacts(ctx, norm_emails, norm_phones)
    if (
        matches
        and extracted_contacts
        and (
            image_contacts
            or phone_from_layout
            or email_from_layout
            or len(matches) != 1
            or not await _same_import_identity(ctx, matches[0], name, norm_emails, norm_phones)
        )
    ):
        matches = []
    created = False
    if matches:
        candidate = matches[0]
        if len(matches) > 1:
            for other in matches[1:]:
                await suggest(ctx, candidate.id, other.id, ["conflicting_contacts"], 0.9)
    else:
        clean = clean_fa(name)
        latin = clean if re.fullmatch(r"[A-Za-z .'-]+", clean) else None
        candidate = Candidate(
            id=new_id("cand"),
            tenant_id=ctx.tenant,
            name=clean,
            name_latin=latin,
            city=city,
            headline=headline,
            links=links or [],
            resana_user_id=resana_user_id,
            tags=[],
            profile={},
            field_sources={
                "name": {"source": source, "confidence": 0.6, "low_confidence": True}
                if extracted_contacts
                else {"source": source, "confidence": 1.0}
            },
        )
        if extracted_contacts:
            for key, values, from_layout in (
                ("phone", norm_phones, phone_from_layout),
                ("email", norm_emails, email_from_layout),
            ):
                if values and (image_contacts or from_layout):
                    candidate.field_sources[key] = {
                        "source": "ocr" if image_contacts else "pdf-layout",
                        "confidence": 0.55 if image_contacts else 0.65,
                        "low_confidence": True,
                    }
        ctx.session.add(candidate)
        created = True
    if city and not candidate.city:
        candidate.city = city
    if headline and not candidate.headline:
        candidate.headline = headline
    if resana_user_id and not candidate.resana_user_id:
        candidate.resana_user_id = resana_user_id
    if links:
        candidate.links = sorted(set(candidate.links or []) | set(links))
    await ctx.session.flush()
    await attach_contacts(
        ctx, candidate, norm_emails, norm_phones, claim=entered_by_applicant or extracted_contacts
    )
    if created or not extracted_contacts:
        reindex(candidate)
    await ctx.session.flush()
    if created:
        await suggest_probable_duplicates(ctx, candidate)
    return candidate, created


async def _of_account(ctx: Ctx, resana_user_id: str | None) -> list[Candidate]:
    if not resana_user_id:
        return []
    found = await ctx.session.scalars(
        select(Candidate)
        .where(
            Candidate.resana_user_id == resana_user_id,
            Candidate.merged_into.is_(None),
            Candidate.deleted_at.is_(None),
        )
        .order_by(Candidate.created_at)
    )
    return list(found.all())


async def attach_contacts(
    ctx: Ctx,
    candidate: Candidate,
    emails: list[str],
    phones: list[str],
    *,
    add: bool = True,
    claim: bool = False,
) -> list[str]:
    existing_emails, existing_phones = await contacts_of(ctx, candidate.id)
    conflicts: list[str] = []
    for kind, values, have in (
        ("email", emails, existing_emails),
        ("phone", phones, existing_phones),
    ):
        for raw in values:
            value = normalize_email(raw) if kind == "email" else normalize_phone(raw)
            if not value or value in have:
                continue
            taken = await ctx.session.scalar(
                select(CandidateContact.candidate_id).where(
                    CandidateContact.kind == kind,
                    CandidateContact.value_normalized == value,
                    CandidateContact.claimed.is_(False),
                )
            )
            keep_claim = claim
            if add and taken and not claim and taken != candidate.id:
                owner = await ctx.session.get(Candidate, taken)
                keep_claim = owner is not None and _review_before_linking(owner)
            if add and (taken is None or keep_claim):
                sources = candidate.field_sources or {}
                name = sources.get("name")
                if (
                    taken is not None
                    and claim
                    and not have
                    and isinstance(name, dict)
                    and name.get("source") == "import"
                    and kind not in sources
                ):
                    candidate.field_sources = {
                        **sources,
                        kind: {"source": "import", "confidence": 0.6, "low_confidence": True},
                    }
                ctx.session.add(
                    CandidateContact(
                        id=new_id("ot"),
                        tenant_id=ctx.tenant,
                        candidate_id=candidate.id,
                        kind=kind,
                        value_normalized=value,
                        is_primary=not have,
                        claimed=taken is not None,
                    )
                )
                have.append(value)
            if taken is not None and taken != candidate.id:
                conflicts.append(taken)
                await suggest(ctx, candidate.id, taken, [f"same_{kind}"], 0.99)
    return conflicts


async def is_only_from(ctx: Ctx, candidate: Candidate, application_id: str | None) -> bool:
    applications = (
        await ctx.session.scalars(
            select(Application.id).where(Application.candidate_id == candidate.id)
        )
    ).all()
    if application_id is None or list(applications) != [application_id]:
        return False
    applied_again = await ctx.session.scalar(
        select(Activity.id)
        .where(
            Activity.application_id == application_id,
            Activity.kind == "application.updated_by_candidate",
        )
        .limit(1)
    )
    return applied_again is None


async def already_applied(ctx: Ctx, candidate_id: str, job_id: str) -> str | None:
    own = await ctx.session.scalar(
        select(Application.id).where(
            Application.candidate_id == candidate_id, Application.job_id == job_id
        )
    )
    if own is not None:
        return own
    pairs = await ctx.session.execute(
        select(DuplicateSuggestion.candidate_a, DuplicateSuggestion.candidate_b).where(
            or_(
                DuplicateSuggestion.candidate_a == candidate_id,
                DuplicateSuggestion.candidate_b == candidate_id,
            ),
            DuplicateSuggestion.status == "open",
            or_(
                DuplicateSuggestion.signals.contains(["same_phone"]),
                DuplicateSuggestion.signals.contains(["same_email"]),
            ),
        )
    )
    others = {person for pair in pairs for person in pair} - {candidate_id}
    if not others:
        return None
    found = await ctx.session.scalar(
        select(Application.id).where(
            Application.candidate_id.in_(others), Application.job_id == job_id
        )
    )
    if found is not None:
        raise ProblemError(
            409,
            "duplicate-application",
            "an applicant with the same mobile or email is already in this job;"
            " merge the two people or mark them as different people first",
            existing_application_id=found,
            same_contact=True,
        )
    return None


async def suggest(
    ctx: Ctx, a: str, b: str, signals: list[str], confidence: float
) -> DuplicateSuggestion | None:
    first, second = sorted((a, b))
    if first == second:
        return None
    existing = await ctx.session.scalar(
        select(DuplicateSuggestion).where(
            DuplicateSuggestion.candidate_a == first, DuplicateSuggestion.candidate_b == second
        )
    )
    if existing is not None:
        existing.signals = sorted(set(existing.signals) | set(signals))
        existing.confidence = max(existing.confidence, confidence)
        return existing
    row = DuplicateSuggestion(
        id=new_id("dup"),
        tenant_id=ctx.tenant,
        candidate_a=first,
        candidate_b=second,
        signals=signals,
        confidence=confidence,
    )
    ctx.session.add(row)
    return row


def _jaccard(a: str, b: str) -> float:
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


type JobEvidence = dict[tuple[str, str], set[tuple[str, str]]]


def _employment(candidate: Candidate) -> JobEvidence:
    profile = candidate.profile if isinstance(candidate.profile, dict) else {}
    history = profile.get("experience")
    evidence: JobEvidence = {}
    if not isinstance(history, list):
        return evidence
    for job in history[:30]:
        if not isinstance(job, dict):
            continue
        title, company = job.get("title"), job.get("company")
        if not isinstance(title, str) or not isinstance(company, str):
            continue
        key = (compact_key(title), compact_key(company))
        if min(map(len, key)) < 3:
            continue
        dates = evidence.setdefault(key, set())
        start, end = (to_ascii_digits(str(job.get(k))) for k in ("from", "to"))
        if (
            all(re.fullmatch(r"(?:1[34]|19|20)[0-9]{2}", y) for y in (start, end))
            and 0 <= int(end) - int(start) <= 75
        ):
            dates.add((start, end))
    return evidence


def _single_substitution(a: str, b: str) -> bool:
    return 6 <= len(a) == len(b) <= 120 and sum(c != d for c, d in zip(a, b, strict=True)) == 1


def _scan_overlap(a: Candidate, b: Candidate, left: JobEvidence, right: JobEvidence) -> bool:
    if not a.name or not b.name or compact_key(a.name) != compact_key(b.name):
        return False
    if not any(_unreviewed_scan(c, k) for c in (a, b) for k in ("email", "phone")):
        return False
    for (title, employer), dates in left.items():
        for (other_title, other_employer), other_dates in right.items():
            if dates.isdisjoint(other_dates):
                continue
            if (title == other_title and _single_substitution(employer, other_employer)) or (
                employer == other_employer and _single_substitution(title, other_title)
            ):
                return True
    return False


_SCAN_YEARS = re.compile(r"(?<!\w)([0-9]{1,5}) *(?:تا|to|[-–—]) *([0-9]{1,5})(?!\w)")
_VALID_YEAR = re.compile(r"(?:1[34]|19|20)[0-9]{2}")
_SCAN_DATES = re.compile(
    r"(?:^|[ |•؛;])(?:بازه زمانی|بازه|زمان|تاریخ|مدت همکاری|مدت اشتغال|period|dates) *:$"
)
_SCAN_ROLE = re.compile(r"(?:^|[ |•؛;])(?:سمت|عنوان شغلی|عنوان سمت|نقش|job title|role|position) *$")
_SCAN_COMPANY = re.compile(
    r"(?:^|[ |•؛;])(?:نام شرکت|شرکت|کارفرما|سازمان|محل کار|company|employer) *$"
)
_SCAN_HEADING = (
    r"(?:^| )(?:(?:سابقه|تجربه) کاری|سوابق (?:کاری|شغلی|حرفه ?ای)|"
    r"تجربیات شغلی|تجربه ?های کاری|work experience|employment history)"
)
_SCAN_WORK_START = re.compile(_SCAN_HEADING + r" *:? *$")
_SCAN_DATE_LAST = re.compile(_SCAN_HEADING + r" *:? +(.{3,120}) ([-–]) (.{3,120}) \2$")
_SCAN_TITLE_START = re.compile(
    _SCAN_HEADING
    + r"(?: *: *| )|(?:^| )(?:سمت|عنوان شغلی|عنوان سمت|نقش|job title|role|position) *: *"
)
_SCAN_WORK_END = re.compile(
    r" (?:تحصیلات|مهارت ?ها|پروژه ?ها|آموزش|education|skills|projects)(?: *:| |$)"
)


def _labelled_scan_role(row: str) -> tuple[str, str] | None:
    dates = _SCAN_DATES.search(row)
    if not dates:
        return None
    labels, _, second = row[: dates.start()].rpartition(":")
    prefix, sep, rest = labels.rpartition(":")
    if not sep:
        return None
    employer_first = _SCAN_COMPANY.search(prefix) is not None
    if not employer_first and not _SCAN_ROLE.search(prefix):
        return None
    label = (_SCAN_ROLE if employer_first else _SCAN_COMPANY).search(rest)
    if not label:
        return None
    first = rest[: label.start()].strip(" |•؛;")
    second = second.strip(" |•؛;")
    if not first or not second or max(len(first), len(second)) > 120:
        return None
    if re.search(r"[@|•؛;]", first + second):
        return None
    return (second, first) if employer_first else (first, second)


def _date_first_columns(text: str, hit: re.Match[str], name: str, reference: JobEvidence) -> bool:
    if len(text) >= 20000 or _SCAN_YEARS.search(text, hit.end()):
        return False
    after = text[hit.end() :]
    tail = after.lstrip()
    spaced = after.startswith((" - ", " – "))
    if not spaced and not tail.startswith(("|", "•", "—")):
        return False
    boundary = _SCAN_WORK_END.search(tail, 0, 310)
    row = tail[: boundary.start()] if boundary else tail
    if len(row) > 260:
        return False
    if spaced:
        delimiters = re.findall(r"(?<= )[-–](?= )", " " + row)
        if delimiters != [row[0], row[0]]:
            return False
        parts = row[1:].split(f" {row[0]} ")
    else:
        parts = row[1:].split(row[0])
    if len(parts) != 2:
        return False
    employer, title = (part.strip() for part in parts)
    return _same_columns(title, employer, name, hit, reference)


def _same_columns(
    title: str, employer: str, name: str, hit: re.Match[str], reference: JobEvidence
) -> bool:
    for value in (employer, title):
        if len(value) > 120 or not all(c.isalpha() or c in " -" for c in value):
            return False
    key = (compact_key(title), compact_key(employer))
    if not all(key) or key[0] == key[1] or compact_key(name) in key:
        return False
    return (hit[1], hit[2]) in reference.get(key, set())


def _dated_scan_labels(text: str, hit: re.Match[str], name: str, reference: JobEvidence) -> bool:
    if len(text) >= 20000 or _SCAN_YEARS.search(text, hit.end()):
        return False
    heading = re.search(_SCAN_HEADING + r"(?: *: *| )", text)
    if not heading or not 0 < hit.start() - heading.end() <= 180:
        return False
    boundary = _SCAN_WORK_END.search(text, hit.end())
    end = boundary.start() if boundary else len(text)
    if end - heading.end() > 340:
        return False
    body = text[heading.end() : end]
    delimiters = re.findall("[|•؛;]", body)
    if len(delimiters) != 2 or delimiters[0] != delimiters[1]:
        return False
    values: dict[str, str] = {}
    for part in body.split(delimiters[0]):
        key, separator, raw = part.strip().partition(":")
        value = raw.strip()
        if not separator or not value or ":" in value:
            return False
        if _SCAN_DATES.fullmatch(key + ":"):
            label = "dates"
        elif _SCAN_ROLE.fullmatch(key):
            label = "role"
        elif _SCAN_COMPANY.fullmatch(key):
            label = "company"
        else:
            return False
        if label in values:
            return False
        values[label] = value
    return values["dates"] == hit[0] and _same_columns(
        values["role"], values["company"], name, hit, reference
    )


def _scan_titles(before: str) -> set[str]:
    markers = list(_SCAN_TITLE_START.finditer(before))
    if markers:
        title = before[markers[-1].end() :].strip()
        if len(title) <= 120 and not re.search(r"[\d|•—؛;:]", title):
            return {compact_key(title)}
        return set()
    tokens = before.split()[-10:]
    return {compact_key(" ".join(tokens[n:])) for n in range(len(tokens))}


def _scan_year_matches(observed: str, known: str) -> bool:
    if _VALID_YEAR.fullmatch(observed):
        return observed == known
    if len(observed) == 4:
        return sum(a != b for a, b in zip(observed, known, strict=True)) == 1
    if len(observed) < 3:
        return bool(observed) and (known.startswith(observed) or known.endswith(observed))
    shorter, longer = sorted((observed, known), key=len)
    return any(longer[:i] + longer[i + 1 :] == shorter for i in range(len(longer)))


def _scan_row(scan: Candidate, other: Candidate, reference: JobEvidence) -> bool:
    if not scan.name or not other.name or compact_key(scan.name) != compact_key(other.name):
        return False
    text = search_key((scan.search_text or "")[:30000])
    corroborated = False
    for index, hit in enumerate(_SCAN_YEARS.finditer(text)):
        if index:
            return False
        start, end = hit.groups()
        known_start = bool(_VALID_YEAR.fullmatch(start))
        known_end = bool(_VALID_YEAR.fullmatch(end))
        if not (known_start or known_end):
            continue
        row = text[max(0, hit.start() - 310) : hit.start()].rstrip()
        if _SCAN_DATES.search(row) and text[hit.end() :].lstrip().startswith(("|", "•", "؛", ";")):
            return known_start and known_end and _dated_scan_labels(text, hit, scan.name, reference)
        if (
            known_start
            and known_end
            and _SCAN_WORK_START.search(row)
            and _date_first_columns(text, hit, scan.name, reference)
        ):
            return True
        if row.endswith((" -", " –")):
            match = _SCAN_DATE_LAST.search(row)
            if (
                not known_start
                or not known_end
                or len(text) >= 20000
                or not match
                or re.search(r" [-–] ", match[1] + " " + match[3])
                or text[hit.start() - 1] != " "
                or (hit.end() < len(text) and not _SCAN_WORK_END.match(text, hit.end()))
                or _SCAN_YEARS.search(text, hit.end())
            ):
                return False
            return _same_columns(match[1], match[3], scan.name, hit, reference)
        if row.endswith(("|", "—", "•", " از")):
            if row.endswith(" از"):
                before, sep, org = row[:-3].rpartition(" در ")
            else:
                before, sep, org = row[:-1].rpartition(row[-1])
            if not sep or not org.strip():
                continue
            titles = _scan_titles(before)
        else:
            labelled = _labelled_scan_role(row)
            if not labelled:
                continue
            title, org = labelled
            titles = {compact_key(title)}
        company = compact_key(org)
        name = compact_key(scan.name)
        for (role, employer), periods in reference.items():
            if (
                company != employer
                or role not in titles
                or name in (role, employer)
                or role == employer
            ):
                continue
            if not periods:
                continue
            if not any(
                _scan_year_matches(start, a) and _scan_year_matches(end, b) for a, b in periods
            ):
                return False
            corroborated = True
    return corroborated


def _resume_similarity(a: Candidate, b: Candidate) -> float:
    left, right = _employment(a), _employment(b)
    for candidate, roles in ((a, left), (b, right)):
        if candidate.name and any(compact_key(candidate.name) == title for title, _ in roles):
            return 0.0
    if left and right:
        for key in left.keys() & right.keys():
            if not left[key] or not right[key]:
                return 1.0
            if any(
                start <= other_end and other_start <= end
                for start, end in left[key]
                for other_start, other_end in right[key]
            ):
                return 1.0
        return 0.65 if _scan_overlap(a, b, left, right) else 0.0
    if left or right:
        scan, known, history = (b, a, left) if left else (a, b, right)
        if any(_unreviewed_scan(scan, k) for k in ("email", "phone")):
            return 0.65 if _scan_row(scan, known, history) else 0.0
    a_text, b_text = a.search_text or "", b.search_text or ""
    if min(len(set(a_text.split())), len(set(b_text.split()))) < 12:
        return 0.0
    similarity = _jaccard(a_text, b_text)
    if left or right:
        other = compact_key(b_text if left else a_text)
        if any(title in other and company in other for title, company in left or right):
            return similarity
        return 0.0
    return similarity if similarity >= 0.85 else 0.0


def _review_order(candidate: Candidate) -> list[Any]:
    profile = candidate.profile if isinstance(candidate.profile, dict) else {}
    jobs = profile.get("experience")
    exact = []
    roles = []
    if isinstance(jobs, list):
        for job in jobs[:5]:
            if not isinstance(job, dict):
                continue
            pair = {key: job.get(key) for key in ("title", "company")}
            if not all(isinstance(s, str) and 3 <= len(s) <= 120 for s in pair.values()):
                continue
            roles.append(Candidate.profile.contains({"experience": [pair]}))
            period = {key: job.get(key) for key in ("from", "to")}
            if all(isinstance(s, str) and 1 <= len(s) <= 12 for s in period.values()):
                exact.append(Candidate.profile.contains({"experience": [{**pair, **period}]}))
    return [
        *(case((or_(*terms), 0), else_=1) for terms in (exact, roles) if terms),
        (Candidate.name == candidate.name).desc(),
        Candidate.updated_at.desc(),
        Candidate.id.desc(),
    ]


type IdentityContacts = dict[str, set[str]]


def _both_channels_differ(left: IdentityContacts, right: IdentityContacts) -> bool:
    return all(
        left.get(kind) and right.get(kind) and left[kind].isdisjoint(right[kind])
        for kind in ("email", "phone")
    )


async def corroborate_file_contacts(
    ctx: Ctx,
    candidate: Candidate,
    fields: dict[str, Any],
    sources: dict[str, Any],
    content_type: str | None,
) -> None:
    is_pdf = content_type == "application/pdf"
    if not is_pdf and content_type not in {"image/jpeg", "image/png"}:
        return
    pending = {
        kind: record
        for kind in ("email", "phone")
        if isinstance(record := sources.get(kind), dict)
        and record.get("source") in ("pdf-layout", "ocr")
        and record.get("low_confidence")
        and "reviewed_contact_id" not in record
    }
    if not pending:
        return
    rows = list(
        await ctx.session.scalars(
            select(CandidateContact).where(
                CandidateContact.tenant_id == ctx.tenant,
                CandidateContact.candidate_id == candidate.id,
                CandidateContact.kind.in_(pending.keys()),
            )
        )
    )
    scans = {}
    for kind, original in pending.items():
        record = dict(original)
        record.pop("layout_contact_id", None)
        record.pop("scan_contact_id", None)
        sources[kind] = record
        items = [row for row in rows if row.kind == kind]
        field = fields.get(kind)
        if (
            len(items) != 1
            or not items[0].is_primary
            or items[0].claimed
            or not isinstance(field, dict)
            or not isinstance(field.get("value"), str)
        ):
            continue
        normalize = normalize_email if kind == "email" else normalize_phone
        if normalize(field["value"]) != items[0].value_normalized:
            continue
        if record["source"] == "pdf-layout":
            if is_pdf and field.get("source") == "pdf-layout":
                record["layout_contact_id"] = items[0].id
        elif (
            field.get("source") in (None, "ocr")
            and isinstance(score := field.get("confidence"), (float, int))
            and not isinstance(score, bool)
            and 0.4 <= score <= 1
        ):
            scans[kind] = items[0].id
    if scans.keys() == {"email", "phone"}:
        for kind, contact_id in scans.items():
            sources[kind]["scan_contact_id"] = contact_id


def _possible_misread(first: str, second: str) -> bool:
    if len(first) > len(second):
        first, second = second, first
    if len(second) - len(first) > 1:
        return False
    if len(first) < len(second):
        index = next((i for i, c in enumerate(first) if c != second[i]), len(first))
        return first[index:] == second[index + 1 :]
    changed = [i for i, c in enumerate(first) if c != second[i]]
    if len(changed) < 2:
        return True
    if len(changed) != 2:
        return False
    i, j = changed
    return i + 1 == j and first[i] == second[j] and first[j] == second[i]


def _distinct_channels(left: IdentityContacts, right: IdentityContacts, *, scanned: bool) -> bool:
    if not _both_channels_differ(left, right):
        return False
    if not scanned:
        return True
    return all(
        not _possible_misread(a, b)
        for kind in ("email", "phone")
        for a in left[kind]
        for b in right[kind]
    )


def _contact_for_distinction(candidate: Candidate, contact: CandidateContact) -> bool:
    if _eligible_contact(candidate, contact.kind, contact.id):
        return True
    source = (candidate.field_sources or {}).get(contact.kind)
    return (
        contact.is_primary
        and isinstance(source, dict)
        and "reviewed_contact_id" not in source
        and (
            (source.get("source") == "pdf-layout" and source.get("layout_contact_id") == contact.id)
            or (source.get("source") == "ocr" and source.get("scan_contact_id") == contact.id)
        )
    )


async def _repeated_import_contacts(
    ctx: Ctx, people: dict[str, Candidate], rows: dict[str, list[CandidateContact]]
) -> dict[str, IdentityContacts]:
    claims: dict[str, dict[str, str]] = {}
    for key, items in rows.items():
        if len(items) != 2 or not all(row.claimed and row.is_primary for row in items):
            continue
        sources = people[key].field_sources or {}
        name = sources.get("name")
        if not isinstance(name, dict) or name.get("source") != "import":
            continue
        pair = {row.kind: row.value_normalized for row in items}
        if pair.keys() != {"email", "phone"}:
            continue
        if any(
            isinstance(source := sources.get(kind), dict)
            and (source.get("source") == "manual" or "reviewed_contact_id" in source)
            for kind in pair
        ):
            continue
        if (
            normalize_email(pair["email"]) == pair["email"]
            and normalize_phone(pair["phone"]) == pair["phone"]
        ):
            claims[key] = pair
    if not claims:
        return {}
    owners = await ctx.session.execute(
        select(CandidateContact, Candidate.field_sources)
        .join(Candidate, CandidateContact.candidate_id == Candidate.id)
        .where(
            Candidate.tenant_id == ctx.tenant,
            CandidateContact.tenant_id == ctx.tenant,
            CandidateContact.claimed.is_(False),
            CandidateContact.is_primary.is_(True),
            Candidate.merged_into.is_(None),
            Candidate.deleted_at.is_(None),
            CandidateContact.value_normalized.in_(
                {value for pair in claims.values() for value in pair.values()}
            ),
        )
    )
    by_value: dict[tuple[str, str], str] = {}
    for contact, fields in owners:
        entry = (fields or {}).get(contact.kind)
        if isinstance(entry, dict) and entry.get("reviewed_contact_id", contact.id) != contact.id:
            continue
        by_value[contact.kind, contact.value_normalized] = contact.candidate_id
    confirmed: dict[str, IdentityContacts] = {}
    for key, pair in claims.items():
        owner = by_value.get(("email", pair["email"]))
        if owner and owner != key and owner == by_value.get(("phone", pair["phone"])):
            confirmed[key] = {kind: {value} for kind, value in pair.items()}
    return confirmed


async def _distinct_namesakes(ctx: Ctx, candidate: Candidate, matches: list[Candidate]) -> set[str]:
    if not matches:
        return set()
    locale = detect_locale(candidate.name)
    people = {other.id: other for other in matches if detect_locale(other.name) == locale}
    if not people:
        return set()
    people[candidate.id] = candidate
    rows = await ctx.session.scalars(
        select(CandidateContact).where(
            CandidateContact.tenant_id == ctx.tenant,
            CandidateContact.candidate_id.in_(people.keys()),
            CandidateContact.kind.in_(("email", "phone")),
        )
    )
    contacts: dict[str, IdentityContacts] = {key: {} for key in people}
    by_person: dict[str, list[CandidateContact]] = {}
    for row in rows:
        by_person.setdefault(row.candidate_id, []).append(row)
        if row.claimed or not _contact_for_distinction(people[row.candidate_id], row):
            continue
        normalize = normalize_email if row.kind == "email" else normalize_phone
        value = normalize(row.value_normalized)
        if value:
            contacts[row.candidate_id].setdefault(row.kind, set()).add(value)
    repeated = await _repeated_import_contacts(ctx, people, by_person)
    contacts.update(repeated)
    own = contacts.pop(candidate.id)
    scans = {
        key
        for key, person in people.items()
        if key in repeated or _unreviewed_scan(person, "email") or _unreviewed_scan(person, "phone")
    }
    return {
        key
        for key, other in contacts.items()
        if _distinct_channels(own, other, scanned=key in scans or candidate.id in scans)
    }


async def suggest_probable_duplicates(ctx: Ctx, candidate: Candidate) -> list[DuplicateSuggestion]:
    if not candidate.name_skeleton or len(candidate.name_skeleton) < 4:
        return []
    others = (
        await ctx.session.scalars(
            select(Candidate)
            .where(
                Candidate.tenant_id == ctx.tenant,
                Candidate.name_skeleton == candidate.name_skeleton,
                Candidate.id != candidate.id,
                Candidate.merged_into.is_(None),
                Candidate.deleted_at.is_(None),
            )
            .order_by(*_review_order(candidate))
            .limit(20)
        )
    ).all()
    matches = [
        (other, similarity)
        for other in others
        if (similarity := _resume_similarity(candidate, other)) >= 0.6
    ]
    distinct = await _distinct_namesakes(ctx, candidate, [other for other, _ in matches])
    out = []
    for other, similarity in matches:
        if other.id in distinct:
            continue
        signals = ["name_transliteration", "resume_similarity"]
        confidence = 0.55 + 0.35 * similarity
        if candidate.city and candidate.city == other.city:
            signals.append("same_city")
            confidence += 0.05
        row = await suggest(ctx, candidate.id, other.id, signals, round(min(confidence, 0.95), 2))
        if row is not None:
            out.append(row)
    return out


async def get_candidate(ctx: Ctx, candidate_id: str) -> Candidate:
    cand = await _resolve(ctx, candidate_id)
    if cand is None or cand.tenant_id != ctx.tenant or cand.deleted_at is not None:
        raise not_found("candidate")
    return cand


async def search(
    ctx: Ctx,
    q: str | None,
    *,
    limit: int,
    offset: int = 0,
    tag: str | None = None,
    city: str | None = None,
) -> tuple[list[Candidate], int]:
    stmt = select(Candidate).where(Candidate.merged_into.is_(None), Candidate.deleted_at.is_(None))
    stmt = stmt.where(await authz.candidate_scope(ctx, directory=True))
    if tag:
        stmt = stmt.where(Candidate.tags.contains([tag]))
    if city:
        stmt = stmt.where(func.lower(Candidate.city) == normalize_fa(city).strip().lower())
    if q:
        stmt = stmt.where(contact_condition(q) if contact_of(q) else search_condition(q))
    total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
    stmt = (
        stmt.order_by(Candidate.updated_at.desc(), Candidate.id.desc()).offset(offset).limit(limit)
    )
    return list((await ctx.session.scalars(stmt)).all()), int(total or 0)


def contact_of(q: str) -> tuple[str, str] | None:
    text = q.strip()
    if "@" in text:
        email = normalize_email(text)
        return ("email", email) if email else None
    digits = compact_key(text)
    if len(digits) >= 10 and digits.isdecimal():
        phone = normalize_phone(text)
        return ("phone", phone) if phone else None
    return None


def contact_condition(q: str) -> Any:
    found = contact_of(q)
    if found is None:
        return Candidate.id.is_(None)
    kind, value = found
    return Candidate.id.in_(
        select(CandidateContact.candidate_id).where(
            CandidateContact.kind == kind, CandidateContact.value_normalized == value
        )
    )


def search_condition(q: str) -> Any:
    words = [w for w in search_key(q).split(" ") if compact_key(w)]
    if not words:
        return Candidate.id.is_(None) if q.strip() else Candidate.id.is_not(None)
    parts = []
    for word in words:
        cond = found_in(Candidate.search_compact, word)
        skeleton = "" if any(ch.isdigit() for ch in word) else phonetic_skeleton(word)
        if len(skeleton) >= 2:
            cond = or_(cond, Candidate.name_skeleton.contains(skeleton))
        parts.append(cond)
    return and_(*parts)


async def merge(ctx: Ctx, keep_id: str, other_id: str) -> CandidateMerge:
    keep = await get_candidate(ctx, keep_id)
    other = await get_candidate(ctx, other_id)
    if keep.id == other.id:
        raise conflict("cannot merge a candidate into itself")
    keep_apps = {
        a.job_id: a
        for a in (
            await ctx.session.scalars(
                select(Application).where(Application.candidate_id == keep.id)
            )
        ).all()
    }
    other_apps = (
        await ctx.session.scalars(select(Application).where(Application.candidate_id == other.id))
    ).all()
    moved, folded = [], []
    for app in other_apps:
        if app.job_id in keep_apps:
            target = keep_apps[app.job_id]
            target.extra_sources = [
                *target.extra_sources,
                {
                    "type": app.source_type,
                    "channel": app.source_channel,
                    "application_id": app.id,
                    "merged": True,
                },
            ]
            folded.append(
                {"id": app.id, "job_id": app.job_id, "status": app.status, "into": target.id}
            )
            app.status = "withdrawn"
            app.candidate_id = keep.id
            app.job_id = f"merged:{app.job_id}"
        else:
            app.candidate_id = keep.id
            moved.append(app.id)
    contacts = (
        await ctx.session.scalars(
            select(CandidateContact).where(CandidateContact.candidate_id == other.id)
        )
    ).all()
    for kind in ("email", "phone"):
        source_detail = (other.field_sources or {}).get(kind) or {}
        if (
            _unreviewed_contact(other, kind) or source_detail.get("reviewed_contact_id")
        ) and not _unreviewed_contact(keep, kind):
            current = await ctx.session.scalar(
                select(CandidateContact)
                .where(CandidateContact.candidate_id == keep.id, CandidateContact.kind == kind)
                .order_by(CandidateContact.is_primary.desc(), CandidateContact.id)
                .limit(1)
            )
            if current:
                original = (keep.field_sources or {}).get(kind) or {}
                source = {"reviewed_contact_id": current.id, **original}
            else:
                source = other.field_sources[kind]
            keep.field_sources = {**(keep.field_sources or {}), kind: source}
    for contact in contacts:
        contact.candidate_id = keep.id
    files = (
        await ctx.session.scalars(
            select(CandidateFile).where(CandidateFile.candidate_id == other.id)
        )
    ).all()
    for f in files:
        f.candidate_id = keep.id
    other.merged_into = keep.id
    keep.tags = sorted(set(keep.tags) | set(other.tags))
    keep.links = sorted(set(keep.links) | set(other.links))
    reindex(keep)
    record = CandidateMerge(
        id=new_id("dup"),
        tenant_id=ctx.tenant,
        kept_id=keep.id,
        merged_id=other.id,
        snapshot={
            "moved": moved,
            "folded": folded,
            "contacts": [c.id for c in contacts],
            "files": [f.id for f in files],
        },
        merged_by=ctx.principal.sub,
        merged_at=ctx.now,
    )
    ctx.session.add(record)
    await ctx.session.execute(
        update(DuplicateSuggestion)
        .where(
            or_(
                (DuplicateSuggestion.candidate_a == min(keep.id, other.id))
                & (DuplicateSuggestion.candidate_b == max(keep.id, other.id)),
            )
        )
        .values(status="merged", decided_by=ctx.principal.sub, decided_at=ctx.now)
    )
    ctx.emit(
        "kadr.candidate.merged",
        {
            "candidate_id": keep.id,
            "merged_candidate_id": other.id,
            "merged_at": ctx.now.isoformat(),
        },
    )
    ctx.audit("candidate.merged", keep.id, {"merged": other.id})
    return record


async def unmerge(ctx: Ctx, keep_id: str) -> CandidateMerge:
    record = await ctx.session.scalar(
        select(CandidateMerge)
        .where(CandidateMerge.kept_id == keep_id, CandidateMerge.undone_at.is_(None))
        .order_by(CandidateMerge.merged_at.desc())
    )
    if record is None:
        raise not_found("merge")
    if ctx.now - record.merged_at > UNMERGE_WINDOW:
        raise conflict("merges can be undone within 30 days")
    other = await ctx.session.get(Candidate, record.merged_id)
    if other is None:
        raise not_found("candidate")
    snap = record.snapshot
    for app_id in snap.get("moved", []):
        app = await ctx.session.get(Application, app_id)
        if app is not None:
            app.candidate_id = other.id
    for item in snap.get("folded", []):
        app = await ctx.session.get(Application, item["id"])
        if app is not None:
            app.candidate_id = other.id
            app.job_id = item["job_id"]
            app.status = item["status"]
        target = await ctx.session.get(Application, item["into"])
        if target is not None:
            target.extra_sources = [
                s for s in target.extra_sources if s.get("application_id") != item["id"]
            ]
    for contact_id in snap.get("contacts", []):
        contact = await ctx.session.get(CandidateContact, contact_id)
        if contact is not None:
            contact.candidate_id = other.id
    for file_id in snap.get("files", []):
        f = await ctx.session.get(CandidateFile, file_id)
        if f is not None:
            f.candidate_id = other.id
    other.merged_into = None
    record.undone_at = ctx.now
    ctx.audit("candidate.unmerged", keep_id, {"restored": other.id})
    return record


async def dismiss_duplicate(ctx: Ctx, suggestion_id: str) -> DuplicateSuggestion:
    row = await ctx.session.get(DuplicateSuggestion, suggestion_id)
    if row is None:
        raise not_found("duplicate suggestion")
    row.status = "dismissed"
    row.decided_by = ctx.principal.sub
    row.decided_at = ctx.now
    return row


async def delete_candidate(ctx: Ctx, candidate: Candidate, reason: str) -> dict[str, int]:
    apps = (
        await ctx.session.scalars(
            select(Application).where(Application.candidate_id == candidate.id)
        )
    ).all()
    app_ids = [a.id for a in apps]
    counts: dict[str, int] = {"applications": len(app_ids)}
    for app in apps:
        stage = await ctx.session.get(Stage, app.stage_id)
        ctx.session.add(
            RetentionHold(
                id=new_id("fact"),
                tenant_id=ctx.tenant,
                job_id=app.job_id,
                stage_category=stage.category if stage else "applied",
                source_type=app.source_type,
                applied_at=app.applied_at,
                reached=[],
            )
        )
    files = (
        await ctx.session.scalars(
            select(CandidateFile).where(CandidateFile.candidate_id == candidate.id)
        )
    ).all()
    for f in files:
        if f.core_file_id:
            try:
                await ctx.platform.delete_file(f.core_file_id)
            except Exception:
                counts["file_delete_failures"] = counts.get("file_delete_failures", 0) + 1
    counts["files"] = len(files)
    interviews = (
        await ctx.session.scalars(
            select(Interview).where(Interview.application_id.in_(app_ids or ["-"]))
        )
    ).all()
    interview_ids = [i.id for i in interviews]
    if app_ids:
        for model in (
            Note,
            VoteRow,
            ScreeningResult,
            CandidateMessage,
            SelfId,
            PortalToken,
            ReviewRequest,
            Offer,
            Scorecard,
            AutomationRun,
            CustomFieldValue,
        ):
            await ctx.session.execute(delete(model).where(model.application_id.in_(app_ids)))
        await ctx.session.execute(
            delete(SchedulingLink).where(SchedulingLink.interview_id.in_(interview_ids or ["-"]))
        )
        await ctx.session.execute(delete(Interview).where(Interview.id.in_(interview_ids or ["-"])))
        await ctx.session.execute(delete(Follow).where(Follow.subject_id.in_(app_ids)))
        await ctx.session.execute(
            update(Activity)
            .where(Activity.application_id.in_(app_ids))
            .values(application_id=None, meta={}, ref=None)
        )
        await ctx.session.execute(delete(Application).where(Application.id.in_(app_ids)))
    await ctx.session.execute(
        delete(BoardApplicant).where(
            or_(
                BoardApplicant.candidate_id == candidate.id,
                BoardApplicant.application_id.in_(app_ids or ["-"]),
            )
        )
    )
    await ctx.session.execute(
        update(Activity).where(Activity.ref == candidate.id).values(ref=None, meta={})
    )
    await ctx.session.execute(
        delete(EarlierApplicant).where(EarlierApplicant.candidate_id == candidate.id)
    )
    await ctx.session.execute(
        delete(CandidateFile).where(CandidateFile.candidate_id == candidate.id)
    )
    await ctx.session.execute(
        delete(CandidateContact).where(CandidateContact.candidate_id == candidate.id)
    )
    await ctx.session.execute(
        delete(DuplicateSuggestion).where(
            or_(
                DuplicateSuggestion.candidate_a == candidate.id,
                DuplicateSuggestion.candidate_b == candidate.id,
            )
        )
    )
    await ctx.session.execute(
        update(Referral)
        .where(Referral.candidate_id == candidate.id)
        .values(candidate_id=None, application_id=None)
    )
    merged_children = (
        await ctx.session.scalars(select(Candidate).where(Candidate.merged_into == candidate.id))
    ).all()
    for child in merged_children:
        await ctx.session.delete(child)
    await ctx.session.delete(candidate)
    ctx.emit(
        "kadr.candidate.deleted",
        {"candidate_id": candidate.id, "reason": reason, "deleted_at": ctx.now.isoformat()},
    )
    ctx.audit("candidate.deleted", candidate.id, {"reason": reason, **counts})
    return counts


async def export_candidate(ctx: Ctx, candidate: Candidate) -> dict[str, Any]:
    emails, phones = await contacts_of(ctx, candidate.id)
    apps = (
        await ctx.session.scalars(
            select(Application).where(Application.candidate_id == candidate.id)
        )
    ).all()
    out_apps = []
    for app in apps:
        scorecards = (
            await ctx.session.scalars(select(Scorecard).where(Scorecard.application_id == app.id))
        ).all()
        screening = await ctx.session.scalar(
            select(ScreeningResult).where(
                ScreeningResult.application_id == app.id, ScreeningResult.current.is_(True)
            )
        )
        out_apps.append(
            {
                "application_id": app.id,
                "job_id": app.job_id,
                "status": app.status,
                "applied_at": app.applied_at.isoformat(),
                "source": app.source_type,
                "answers": app.answers,
                "screening": {
                    "band": screening.band,
                    "criteria": [
                        {"text": c.get("text"), "verdict": c.get("verdict")}
                        for c in screening.criteria
                    ],
                }
                if screening
                else None,
                "evaluations": [
                    {
                        "ratings": [a.get("rating") for a in s.attributes],
                        "recommendation": s.recommendation,
                    }
                    for s in scorecards
                ],
            }
        )
    return {
        "candidate": {
            "id": candidate.id,
            "name": candidate.name,
            "emails": emails,
            "phones": phones,
            "city": candidate.city,
            "links": candidate.links,
            "profile": candidate.profile,
        },
        "applications": out_apps,
        "exported_at": ctx.now.isoformat(),
    }


async def count_candidates(ctx: Ctx) -> int:
    return int(
        await ctx.session.scalar(
            select(func.count()).select_from(Candidate).where(Candidate.merged_into.is_(None))
        )
        or 0
    )


def ensure_valid_contact(email: str | None, phone: str | None) -> tuple[str | None, str | None]:
    e = normalize_email(email) if email else None
    p = normalize_phone(phone) if phone else None
    if email and e is None:
        raise ProblemError(422, "validation-error", "invalid email", field="email")
    if phone and p is None:
        raise ProblemError(422, "validation-error", "invalid mobile number", field="phone")
    return e, p
