import asyncio
import codecs
import contextlib
import html as html_lib
import io
import math
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

import structlog
from docx import Document
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.text import clean_fa, normalize_email, normalize_phone, to_ascii_digits
from kadr_platform import outbox
from kadr_platform.errors import ProblemError
from kadr_platform.models import StoredFile
from kadr_platform.runtime import Runtime
from kadr_platform.services import ai, files

log = structlog.get_logger(__name__)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<![\w@+])(?P<dial>(?:\+98|0098|98)[ \t-]?|0)?"
    r"(?P<mobile>9\d{2}[ \t-]?\d{3}[ \t-]?\d{4})(?P<trailing>[ \t]*\+)?(?![\w@+])"
)
LINK = re.compile(
    r"https?://[^\s)>\]]+|(?:www\.)?(?:linkedin\.com|github\.com|gitlab\.com)/[^\s)>\]]+",
    re.IGNORECASE,
)
PERSIAN = re.compile(r"[؀-ۿ]")
FONTS = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"
RESUME_PROMPT = "prompts/platform/resume_fields"
MIN_TEXT = 40
_PDFIUM = threading.Lock()


def _pdf_text(data: bytes) -> list[str]:
    reader = PdfReader(io.BytesIO(data))
    return [(page.extract_text() or "").strip() for page in reader.pages[:30]]


def _docx_text(data: bytes) -> list[str]:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(dict.fromkeys(cells)))
    return ["\n".join(parts)]


RTF_TOKEN = re.compile(
    r"\\([a-z]{1,32})(-?\d{1,10})? ?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|[\r\n]+|(.)",
    re.IGNORECASE | re.DOTALL,
)
RTF_SKIPPED = frozenset(
    {
        "colortbl",
        "datastore",
        "filetbl",
        "fonttbl",
        "footer",
        "footerf",
        "footerl",
        "footerr",
        "generator",
        "header",
        "headerf",
        "headerl",
        "headerr",
        "info",
        "latentstyles",
        "listoverridetable",
        "listtable",
        "object",
        "pict",
        "revtbl",
        "rsidtbl",
        "stylesheet",
        "themedata",
        "xmlnstbl",
    }
)
RTF_TEXT = {
    "par": "\n",
    "line": "\n",
    "sect": "\n\n",
    "page": "\n\n",
    "tab": "\t",
    "emdash": "\u2014",
    "endash": "\u2013",
    "bullet": "\u2022",
    "lquote": "\u2018",
    "rquote": "\u2019",
    "ldblquote": "\u201c",
    "rdblquote": "\u201d",
}


def _codec(name: str) -> str:
    try:
        return codecs.lookup(name).name
    except LookupError:
        return "cp1252"


def _rtf_text(data: bytes) -> list[str]:
    out: list[str] = []
    groups: list[tuple[int, bool]] = []
    ignorable, unicode_skip, skip, codepage = False, 1, 0, "cp1252"
    for match in RTF_TOKEN.finditer(data.decode("latin-1")):
        word, arg, hexcode, symbol, brace, char = match.groups()
        if brace:
            skip = 0
            if brace == "{":
                groups.append((unicode_skip, ignorable))
            elif groups:
                unicode_skip, ignorable = groups.pop()
        elif symbol:
            skip = 0
            if symbol == "*":
                ignorable = True
            elif not ignorable and symbol in "{}\\~":
                out.append("\xa0" if symbol == "~" else symbol)
        elif word:
            skip = 0
            name = word.lower()
            if name in RTF_SKIPPED:
                ignorable = True
            elif name == "ansicpg" and arg:
                codepage = _codec(f"cp{arg}")
            elif ignorable:
                continue
            elif name in RTF_TEXT:
                out.append(RTF_TEXT[name])
            elif name == "uc" and arg:
                unicode_skip = int(arg)
            elif name == "u" and arg:
                out.append(chr(int(arg) % 65536))
                skip = unicode_skip
        elif hexcode or char:
            if skip:
                skip -= 1
            elif not ignorable:
                out.append(
                    bytes([int(hexcode, 16)]).decode(codepage, "replace") if hexcode else char
                )
    return ["".join(out).strip()]


def _ocr_images(images: list[bytes], command: str, languages: str) -> list[str]:
    from kadr_common.ocr_scan import ocr_input

    out: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        for index, image in enumerate(images):
            source = Path(tmp) / f"page-{index}.png"
            source.write_bytes(ocr_input(image))
            result = subprocess.run(
                [command, str(source), "stdout", "-l", languages, "--psm", "4"],
                capture_output=True,
                timeout=120,
                check=False,
            )
            out.append(result.stdout.decode("utf-8", errors="replace").strip())
    return out


_PDF_RASTER_SCALE = 2.5
_MIN_OCR_SCALE = 1.5
_MAX_RASTER_SIDE = 6_000
_MAX_RASTER_PIXELS = 10_000_000


def _ocr_scale(width: float, height: float) -> float:
    maximum = _MAX_RASTER_SIDE / _MIN_OCR_SCALE
    if not (0 < width <= maximum and 0 < height <= maximum):
        raise ValueError("PDF page exceeds readable OCR dimensions")

    def fits(scale: float) -> bool:
        w, h = math.ceil(width * scale), math.ceil(height * scale)
        return max(w, h) <= _MAX_RASTER_SIDE and w * h <= _MAX_RASTER_PIXELS

    if fits(_PDF_RASTER_SCALE):
        return _PDF_RASTER_SCALE
    if not fits(_MIN_OCR_SCALE):
        raise ValueError("PDF page exceeds readable OCR dimensions")
    smaller, larger = _MIN_OCR_SCALE, _PDF_RASTER_SCALE
    for _ in range(20):
        middle = (smaller + larger) / 2
        if fits(middle):
            smaller = middle
        else:
            larger = middle
    return smaller


def _pdf_images(data: bytes, limit: int = 8) -> list[bytes]:
    import pypdfium2

    images: list[bytes] = []
    with _PDFIUM, contextlib.closing(pypdfium2.PdfDocument(data)) as pdf:
        for index in range(min(len(pdf), limit)):
            with (
                contextlib.closing(pdf[index]) as page,
                contextlib.closing(page.render(scale=_ocr_scale(*page.get_size()))) as bitmap,
            ):
                buffer = io.BytesIO()
                bitmap.to_pil().save(buffer, format="PNG")
                images.append(buffer.getvalue())
    return images


def _layout_text(data: bytes, index: int) -> str:
    import pypdfium2

    with (
        _PDFIUM,
        contextlib.closing(pypdfium2.PdfDocument(data)) as pdf,
        contextlib.closing(pdf[index]) as page,
        contextlib.closing(page.get_textpage()) as text,
    ):
        if text.count_chars() > 30000:
            return ""
        return str(text.get_text_bounded())


_MOBILE_LABELS = {
    "موبایل",
    "همراه",
    "تلفن",
    "تلفنهمراه",
    "شمارهتماس",
    "شمارهتلفن",
    "شمارهموبایل",
    "شمارههمراه",
    "شمارهتلفنهمراه",
    "تماس",
}


def _mobile_line(line: str) -> tuple[str, ...] | None:
    text = clean_fa(line)
    if ":" in text:
        label, text = text.split(":", 1)
        label = label.replace(" ", "").replace("\u200c", "")
        if label not in _MOBILE_LABELS and label[::-1] not in _MOBILE_LABELS:
            return None
    text = text.strip()
    if not re.fullmatch(r"[+۰-۹٠-٩][۰-۹٠-٩ +\-]{9,22}", text) or text.count("+") > 1:
        return None
    if "+" in text and not (text.startswith("+") or " +" in text):
        return None
    groups = tuple(re.findall("[0-9]+", to_ascii_digits(text)))
    if len("".join(groups)) not in ({12} if "+" in text else {11, 12, 14}):
        return None
    if len(groups) > 1 and tuple(map(len, groups)) not in {
        (4, 3, 4),
        (4, 3, 3, 4),
        (2, 3, 3, 4),
        (4, 3, 3, 2),
    }:
        return None
    return groups


def _layout_phone(data: bytes, pages: list[str]) -> str | None:
    if len(data) > 10 * 1024 * 1024:
        return None
    numbers = [
        (index, digits)
        for index, page in enumerate(pages[:8])
        for line in page[:30000].splitlines()
        if (digits := _mobile_line(line))
    ]
    if len(numbers) != 1:
        return None
    index, layer = numbers[0]
    raw = "".join(layer)
    mobile = r"(?:0|(?:00)?98)9[0-9]{9}"
    if re.fullmatch(mobile, raw):
        return None
    readings = {raw[::-1], "".join(group[::-1] for group in layer)}
    possible = {value for value in readings if re.fullmatch(mobile, value)}
    if not possible:
        return None
    try:
        layout = _layout_text(data, index)
    except Exception:
        return None
    found = [groups for line in layout.splitlines() if (groups := _mobile_line(line))]
    if len(found) != 1 or found[0] == layer:
        return None
    corroborated = possible & {"".join(found[0]), "".join(reversed(found[0]))}
    if len(corroborated) != 1:
        return None
    return normalize_phone(corroborated.pop())


def _layout_email(data: bytes, pages: list[str], address: str) -> str | None:
    if len(data) > 10 * 1024 * 1024:
        return None
    occurrences = [
        index
        for index, page in enumerate(pages[:8])
        for match in EMAIL.finditer(page[:30000])
        if normalize_email(match[0]) == address
    ]
    if len(occurrences) != 1:
        return None
    try:
        layout = _layout_text(data, occurrences[0])
    except Exception:
        return None
    found = [normalize_email(match[0]) for match in EMAIL.finditer(layout)]
    if len(found) != 1 or not (separate := found[0]):
        return None
    if separate == address:
        return address
    if not address.endswith(separate) or not separate.isascii():
        return None
    prefix = clean_fa(address[: -len(separate)])
    if not re.fullmatch("[؀-ۿ]+", prefix):
        return None
    for line in layout.splitlines():
        normalized = to_ascii_digits(line).casefold()
        if separate in normalized:
            label = clean_fa(normalized.replace(separate, "").strip(" :"))
            if ":" in normalized and prefix in label.split():
                return separate
    return None


def _pdf_contacts(data: bytes, pages: list[str], fields: dict[str, dict[str, Any]]) -> None:
    if "phone" not in fields and (phone := _layout_phone(data, pages)):
        fields["phone"] = {"value": phone, "confidence": 0.65, "source": "pdf-layout"}
    email = fields.get("email")
    if not email:
        return
    address = str(email["value"])
    if not re.match(r"^[؀-ۿ]+[a-z0-9]", address):
        return
    verified = _layout_email(data, pages, address)
    if not verified:
        del fields["email"]
    elif verified != address:
        fields["email"] = {"value": verified, "confidence": 0.65, "source": "pdf-layout"}


def ocr_available(rt: Runtime) -> bool:
    return bool(rt.settings.ocr_command and shutil.which(rt.settings.ocr_command))


def extract_pages(rt: Runtime, data: bytes, content_type: str) -> tuple[list[str], str]:
    method = "text"
    if content_type == "application/pdf":
        pages = _pdf_text(data)
        if sum(len(p) for p in pages) < MIN_TEXT and ocr_available(rt):
            pages = _ocr_images(
                _pdf_images(data), str(rt.settings.ocr_command), rt.settings.ocr_languages
            )
            method = "ocr"
        return pages, method
    if content_type == files.DOCX:
        return _docx_text(data), method
    if content_type in ("application/rtf", "text/rtf"):
        return _rtf_text(data), method
    if content_type.startswith("image/"):
        if not ocr_available(rt):
            return [], "unsupported"
        return _ocr_images([data], str(rt.settings.ocr_command), rt.settings.ocr_languages), "ocr"
    if content_type.startswith("text/"):
        return [data.decode("utf-8", errors="replace")], method
    return [], "unsupported"


def contact_fields(pages: list[str]) -> dict[str, dict[str, Any]]:
    original = "\n".join(pages)
    text = to_ascii_digits(original)
    out: dict[str, dict[str, Any]] = {}
    emails = [e for e in (normalize_email(m.group(0)) for m in EMAIL.finditer(text)) if e]
    if emails:
        out["email"] = {"value": emails[0], "confidence": 0.98, "source": "pattern"}
    for match in PHONE.finditer(text):
        if match["trailing"] and (match["dial"] or "").rstrip(" \t-") != "98":
            continue
        if re.search(r"(?:\+|00)\d{1,3}[ \t-]+$", text[max(0, match.start() - 12) : match.start()]):
            continue
        if phone := normalize_phone("0" + match["mobile"]):
            raw = re.sub(r"[ \t-]", "", original[match.start() : match.end()])
            digits = to_ascii_digits(raw)
            ambiguous = (
                re.fullmatch(r"[۰-۹٠-٩]{11}", raw) is not None
                and digits.startswith("09")
                and digits.endswith("90")
                and digits != digits[::-1]
            )
            out["phone"] = {
                "value": phone,
                "confidence": 0.60 if ambiguous else 0.95,
                "source": "pattern",
            }
            break
    links = sorted({m.group(0).rstrip(".,;") for m in LINK.finditer(text)})
    if links:
        out["links"] = {"value": links, "confidence": 0.97, "source": "pattern"}
    return out


def language_of(pages: list[str]) -> str | None:
    text = "".join(pages)
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    return "fa" if len(PERSIAN.findall(text)) / len(letters) > 0.3 else "en"


async def structured_fields(
    session: AsyncSession,
    rt: Runtime,
    pages: list[str],
    *,
    org_id: str | None,
    product: str,
    locale: str,
) -> dict[str, dict[str, Any]]:
    if not rt.llm.configured:
        return {}
    text = "\n\n".join(f"[page {i}]\n{p[:6000]}" for i, p in enumerate(pages, start=1))[:16000]
    try:
        result = await ai.run_prompt(
            session,
            rt,
            prompt_id=RESUME_PROMPT,
            payload={"text": text},
            product="platform",
            org_id=None,
            locale=locale,
        )
    except ProblemError as exc:
        log.info("documents.fields_unavailable", reason=exc.code, product=product, org_id=org_id)
        return {}
    output = result["output"]
    fields: dict[str, dict[str, Any]] = {}
    for key in ("name", "headline", "city", "years_experience", "skills", "education", "languages"):
        item = output.get(key)
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        if value in (None, "", []):
            continue
        fields[key] = {
            "value": value,
            "confidence": float(item.get("confidence") or 0.5),
            "source": "ai",
            "model_version": result["model_version"],
        }
    return fields


async def parse(
    session: AsyncSession, rt: Runtime, stored: StoredFile, *, product: str, locale: str = "en"
) -> dict[str, Any]:
    if stored.scan_status in ("queued", "awaiting_upload"):
        raise ProblemError(409, "scan_pending", "the file is still being scanned")
    data = await files.read(rt, stored)
    try:
        pages, method = await asyncio.to_thread(extract_pages, rt, data, stored.content_type)
    except Exception as exc:
        log.warning("documents.extract_failed", file_id=stored.id, error=str(exc)[:200])
        pages, method = [], "failed"
    pages = [re.sub(r"[ \t]+", " ", p).strip() for p in pages]
    if not "".join(pages).strip():
        await outbox.emit(
            session,
            "core.document.parsed",
            key=stored.id,
            org_id=stored.org_id,
            data={"file_id": stored.id, "status": "failed", "product": product},
        )
        return {
            "document_id": stored.id,
            "status": "failed",
            "pages": [],
            "fields": {},
            "language": None,
            "method": method,
        }
    fields = contact_fields(pages)
    if method == "text" and stored.content_type == "application/pdf":
        await asyncio.to_thread(_pdf_contacts, data, pages, fields)
    fields.update(
        await structured_fields(
            session, rt, pages, org_id=stored.org_id, product=product, locale=locale
        )
    )
    await outbox.emit(
        session,
        "core.document.parsed",
        key=stored.id,
        org_id=stored.org_id,
        data={"file_id": stored.id, "status": "parsed", "product": product, "method": method},
    )
    return {
        "document_id": stored.id,
        "status": "parsed",
        "pages": pages,
        "fields": fields,
        "language": language_of(pages),
        "method": method,
    }


BASE_CSS = """
@page { size: A4; margin: 22mm 18mm; @bottom-center { content: counter(page) " / " counter(pages); font-size: 9pt; color: #8A8FA3; } }
@font-face { font-family: Vazirmatn; src: url('%(fa)s') format('woff2'); }
@font-face { font-family: Sora; src: url('%(en)s') format('woff2'); }
html { font-family: Vazirmatn, Sora, sans-serif; font-size: 11pt; color: #0B1020; line-height: 1.85; }
h1, h2, h3 { line-height: 1.4; }
table { border-collapse: collapse; width: 100%%; }
td, th { border: 1px solid #E7E2D8; padding: 6pt 8pt; text-align: start; }
"""


def _cell(value: Any) -> str:
    if isinstance(value, dict):
        rows = "".join(
            f"<tr><th>{html_lib.escape(str(k))}</th><td>{_cell(v)}</td></tr>"
            for k, v in value.items()
        )
        return f"<table>{rows}</table>"
    if isinstance(value, list):
        return "<ul>" + "".join(f"<li>{_cell(v)}</li>" for v in value) + "</ul>"
    return html_lib.escape("" if value is None else str(value))


def html_from_data(title: str, data: dict[str, Any], locale: str = "fa") -> str:
    direction = "rtl" if locale == "fa" else "ltr"
    lang = "fa" if locale == "fa" else "en"
    heading = html_lib.escape(str(data.get("title") or title).replace("_", " "))
    body = {k: v for k, v in data.items() if k != "title"}
    return (
        f'<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8">'
        f"<title>{heading}</title></head><body><h1>{heading}</h1>{_cell(body)}</body></html>"
    )


def _render_pdf(html: str) -> bytes:
    from weasyprint import CSS, HTML

    css = CSS(
        string=BASE_CSS
        % {
            "fa": (FONTS / "Vazirmatn-Arabic.woff2").as_uri(),
            "en": (FONTS / "Sora-Latin.woff2").as_uri(),
        }
    )
    return bytes(HTML(string=html, base_url=str(FONTS)).write_pdf(stylesheets=[css]))


async def render(
    session: AsyncSession, rt: Runtime, *, html: str, title: str, org_id: str | None, product: str
) -> dict[str, Any]:
    if not html.strip():
        raise ProblemError(422, "validation_error", "html is required")
    pdf = await asyncio.to_thread(_render_pdf, html)
    safe = re.sub(r"[^\w؀-ۿ -]+", "", title).strip()[:80] or "document"
    stored = await files.store_bytes(
        session,
        rt,
        org_id=org_id,
        product=product,
        name=f"{safe}.pdf",
        content_type="application/pdf",
        data=pdf,
    )
    await outbox.emit(
        session,
        "core.document.rendered",
        key=stored.id,
        org_id=org_id,
        data={"file_id": stored.id, "product": product},
    )
    return {
        "document_id": stored.id,
        "file_id": stored.id,
        "url": files.signed_url(rt, stored.id, 3600),
        "sha256": stored.sha256,
        "content_type": "application/pdf",
        "size": stored.size,
    }
