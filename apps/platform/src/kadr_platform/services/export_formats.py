import csv
import html as html_lib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from kadr_common.jalali import TEHRAN, gregorian_to_jalali
from kadr_common.text import to_fa_digits

FORMATS = ("xlsx", "csv", "pdf", "json")
CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "pdf": "application/pdf",
    "json": "application/json",
}
CALENDARS = ("jalali", "gregorian")
PDF_ROW_LIMIT = 2000
FLATTEN_DEPTH = 2
FONTS = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"
ISO = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$"
)
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
EXCEL_EPOCH = date(1899, 12, 30)

LABELS: dict[str, tuple[str, str]] = {
    "id": ("ID", "شناسه"),
    "title": ("Title", "عنوان"),
    "name": ("Name", "نام"),
    "display_name": ("Name", "نام"),
    "full_name": ("Name", "نام"),
    "email": ("Email", "ایمیل"),
    "phone": ("Phone", "تلفن"),
    "mobile": ("Mobile", "موبایل"),
    "status": ("Status", "وضعیت"),
    "stage": ("Stage", "مرحله"),
    "role": ("Role", "نقش"),
    "city": ("City", "شهر"),
    "branch": ("Branch", "شعبه"),
    "job": ("Job", "آگهی"),
    "job_id": ("Job ID", "شناسه‌ی آگهی"),
    "job_title": ("Job", "آگهی"),
    "candidate": ("Candidate", "کاندید"),
    "candidate_name": ("Candidate", "کاندید"),
    "source": ("Source", "منبع"),
    "score": ("Score", "امتیاز"),
    "count": ("Count", "تعداد"),
    "total": ("Total", "جمع"),
    "position_title": ("Position", "سمت"),
    "start_date": ("Start date", "تاریخ شروع"),
    "created_at": ("Created", "ایجاد"),
    "updated_at": ("Updated", "به‌روزرسانی"),
    "published_at": ("Published", "انتشار"),
    "applied_at": ("Applied", "درخواست"),
    "joined_at": ("Joined", "عضویت"),
    "decided_at": ("Decided", "تصمیم"),
    "at": ("Time", "زمان"),
    "actor": ("Actor", "انجام‌دهنده"),
    "action": ("Action", "اقدام"),
    "subject": ("Subject", "موضوع"),
    "product": ("Product", "محصول"),
    "goal": ("Goal", "هدف"),
    "steps": ("Steps", "گام‌ها"),
    "class": ("Class", "رده"),
    "decided_by": ("Decided by", "تصمیم‌گیرنده"),
    "employment_type": ("Employment", "نوع همکاری"),
    "remote_type": ("Work mode", "محل کار"),
    "headcount": ("Headcount", "تعداد نیرو"),
    "applications": ("Applications", "درخواست‌ها"),
    "hires": ("Hires", "استخدام‌ها"),
    "owner": ("Owner", "مسئول"),
    "tags": ("Tags", "برچسب‌ها"),
    "team": ("Team", "تیم"),
    "department": ("Department", "واحد"),
    "location": ("Location", "مکان"),
    "type": ("Type", "نوع"),
    "kind": ("Kind", "نوع"),
    "priority": ("Priority", "اولویت"),
    "due_at": ("Due", "مهلت"),
    "starts_at": ("Starts", "شروع"),
    "ends_at": ("Ends", "پایان"),
    "referrer": ("Referrer", "معرف"),
    "reward": ("Reward", "پاداش"),
    "amount": ("Amount", "مبلغ"),
    "currency": ("Currency", "واحد پول"),
    "paid_at": ("Paid", "پرداخت"),
    "program": ("Program", "برنامه"),
    "skills": ("Skills", "مهارت‌ها"),
    "description": ("Description", "شرح"),
    "url": ("Link", "لینک"),
    "progress": ("Progress", "پیشرفت"),
    "user": ("Person", "فرد"),
    "user_id": ("Person ID", "شناسه‌ی فرد"),
    "answer": ("Answer", "پاسخ"),
    "model": ("Model", "مدل"),
    "automation": ("Automation", "خودکارسازی"),
    "details": ("Details", "جزئیات"),
    "counts": ("Counts", "شمارش"),
    "new": ("New", "جدید"),
    "needs_review": ("Needs review", "نیازمند بررسی"),
    "hired_count": ("Hired", "استخدام‌شده"),
    "channels": ("Channels", "کانال‌ها"),
    "readiness": ("Readiness", "آمادگی"),
    "web_url": ("Link", "لینک"),
    "offer_status": ("Offer", "پیشنهاد همکاری"),
    "contract_status": ("Contract", "قرارداد"),
    "documents_required": ("Documents required", "مدارک لازم"),
    "documents_accepted": ("Documents accepted", "مدارک پذیرفته"),
    "documents_missing": ("Documents missing", "مدارک ناقص"),
    "tasks": ("Tasks", "کارها"),
    "tasks_done": ("Tasks done", "کارهای انجام‌شده"),
    "tasks_overdue": ("Tasks overdue", "کارهای دیرکرد"),
    "probation_end_date": ("Probation ends", "پایان دوره‌ی آزمایشی"),
    "probation_review_status": ("Probation review", "ارزیابی دوره‌ی آزمایشی"),
    "new_hire_id": ("New hire ID", "شناسه‌ی نیروی جدید"),
    "application_id": ("Application ID", "شناسه‌ی درخواست"),
    "candidate_id": ("Candidate ID", "شناسه‌ی کاندید"),
    "band": ("Band", "دسته"),
    "openings": ("Openings", "موقعیت‌ها"),
    "slots": ("Slots", "نوبت‌ها"),
    "address": ("Address", "آدرس"),
    "rewards": ("Rewards", "پاداش‌ها"),
    "referrals": ("Referrals", "معرفی‌ها"),
    "hash": ("Hash", "اثر انگشت"),
    "agent": ("Agent", "عامل"),
    "summary": ("Summary", "خلاصه"),
    "last_login_at": ("Last sign-in", "آخرین ورود"),
    "dataset": ("Dataset", "داده"),
    "format": ("Format", "قالب"),
    "rows": ("Rows", "ردیف‌ها"),
    "assignee": ("Assignee", "مسئول کار"),
    "q": ("Search", "جستجو"),
    "days": ("Last days", "چند روز اخیر"),
    "stage_id": ("Stage ID", "شناسه‌ی مرحله"),
    "stage_category": ("Stage group", "گروه مرحله"),
    "starting_within_days": ("Starting within (days)", "شروع تا چند روز آینده"),
    "question": ("Question", "سؤال"),
    "branch_id": ("Branch ID", "شناسه‌ی شعبه"),
    "program_id": ("Program ID", "شناسه‌ی برنامه"),
    "week_start": ("Week starting", "شروع هفته"),
}


@dataclass
class Column:
    key: str
    label: str


@dataclass
class Table:
    title: str
    columns: list[Column]
    rows: list[list[Any]]
    locale: str = "en"
    calendar: str = "gregorian"
    company: str = ""
    source: str = ""
    filters: dict[str, Any] = field(default_factory=dict)
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def rtl(self) -> bool:
        return self.locale == "fa"


def label_for(key: str, locale: str) -> str:
    leaf = key.rsplit(".", 1)[-1]
    known = LABELS.get(key) or LABELS.get(leaf)
    if known is not None:
        text = known[1] if locale == "fa" else known[0]
        if leaf != key and key not in LABELS:
            return f"{label_for(key.rsplit('.', 1)[0], locale)} · {text}"
        return text
    words = key.replace(".", " ").replace("_", " ").strip()
    return words[:1].upper() + words[1:] if words else key


def _flatten(value: Any, prefix: str, out: dict[str, Any], depth: int) -> None:
    if isinstance(value, dict) and depth < FLATTEN_DEPTH:
        for key, inner in value.items():
            _flatten(inner, f"{prefix}.{key}" if prefix else str(key), out, depth + 1)
        return
    out[prefix] = value


def flatten(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        return {"value": item}
    out: dict[str, Any] = {}
    _flatten(item, "", out, 0)
    return out


def find_rows(data: Any) -> list[Any]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "results", "rows", "data", "records"):
            value = data.get(key)
            if isinstance(value, list):
                return value
        for value in data.values():
            if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
                return value
        return [data]
    return [] if data is None else [data]


def build_table(
    items: list[Any],
    *,
    title: str,
    locale: str,
    calendar: str,
    columns: list[str] | None = None,
    company: str = "",
    source: str = "",
    filters: dict[str, Any] | None = None,
) -> Table:
    flat = [flatten(item) for item in items]
    keys: list[str] = []
    for row in flat:
        for key in row:
            if key not in keys:
                keys.append(key)
    if columns:
        wanted = [c for c in columns if c in keys]
        keys = wanted or keys
    ordered = sorted(keys, key=lambda k: 0 if k == "id" else 1)
    return Table(
        title=title,
        columns=[Column(key=k, label=label_for(k, locale)) for k in ordered],
        rows=[[row.get(k) for k in ordered] for row in flat],
        locale=locale,
        calendar=calendar if calendar in CALENDARS else "gregorian",
        company=company,
        source=source,
        filters=dict(filters or {}),
    )


def parse_moment(value: str) -> datetime | date | None:
    match = ISO.match(value.strip())
    if match is None:
        return None
    year, month, day, hour, _minute, _second, zone = match.groups()
    try:
        if hour is None:
            return date(int(year), int(month), int(day))
        text = value.strip().replace(" ", "T")
        if zone == "Z":
            text = text[:-1] + "+00:00"
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(TEHRAN)


def show_moment(moment: datetime | date, calendar: str) -> str:
    day = moment.date() if isinstance(moment, datetime) else moment
    text = str(gregorian_to_jalali(day)) if calendar == "jalali" else day.isoformat()
    if isinstance(moment, datetime):
        text += f" {moment:%H:%M}"
    return text


def display(value: Any, table: Table) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        yes, no = ("بله", "خیر") if table.locale == "fa" else ("Yes", "No")
        return yes if value else no
    if isinstance(value, datetime):
        return show_moment(value.astimezone(TEHRAN), table.calendar)
    if isinstance(value, date):
        return show_moment(value, table.calendar)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        moment = parse_moment(value)
        return show_moment(moment, table.calendar) if moment is not None else value
    if isinstance(value, list):
        if all(not isinstance(v, (dict, list)) for v in value):
            return ", ".join(display(v, table) for v in value)
        return json.dumps(value, ensure_ascii=False, default=str)
    return json.dumps(value, ensure_ascii=False, default=str)


def _safe_csv(text: str) -> str:
    return "'" + text if text.startswith(FORMULA_START) else text


def to_csv(table: Table) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow([_safe_csv(c.label) for c in table.columns])
    for row in table.rows:
        writer.writerow(
            [
                value
                if isinstance(value, (int, float)) and not isinstance(value, bool)
                else _safe_csv(display(value, table))
                for value in row
            ]
        )
    return ("﻿" + out.getvalue()).encode("utf-8")


def to_json(table: Table) -> bytes:
    payload = {
        "title": table.title,
        "source": table.source,
        "company": table.company,
        "generated_at": table.generated_at.isoformat(),
        "filters": table.filters,
        "columns": [{"key": c.key, "label": c.label} for c in table.columns],
        "rows": [
            {c.key: value for c, value in zip(table.columns, row, strict=True)}
            for row in table.rows
        ],
    }
    return json.dumps(payload, ensure_ascii=False, default=str, indent=2).encode("utf-8")


def column_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def _xml_text(text: str) -> str:
    return html_lib.escape(ILLEGAL_XML.sub("", text), quote=True)


def _excel_serial(moment: datetime | date) -> float:
    if isinstance(moment, datetime):
        days = (moment.date() - EXCEL_EPOCH).days
        seconds = moment.hour * 3600 + moment.minute * 60 + moment.second
        return round(days + seconds / 86400, 6)
    return float((moment - EXCEL_EPOCH).days)


def _cell(ref: str, value: Any, table: Table, style: int = 0) -> str:
    styled = f' s="{style}"' if style else ""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        value = display(value, table)
    elif isinstance(value, (int, float)):
        return f'<c r="{ref}"{styled}><v>{value}</v></c>'
    moment: datetime | date | None = None
    if isinstance(value, datetime):
        moment = value.astimezone(TEHRAN)
    elif isinstance(value, date):
        moment = value
    elif isinstance(value, str):
        moment = parse_moment(value)
    if moment is not None and table.calendar == "gregorian" and not style:
        number = _excel_serial(moment)
        kind = 2 if isinstance(moment, datetime) else 3
        return f'<c r="{ref}" s="{kind}"><v>{number}</v></c>'
    text = display(value, table)
    space = ' xml:space="preserve"' if text != text.strip() else ""
    return f'<c r="{ref}" t="inlineStr"{styled}><is><t{space}>{_xml_text(text)}</t></is></c>'


def _widths(table: Table) -> list[float]:
    widths: list[float] = []
    for index, column in enumerate(table.columns):
        longest = len(column.label)
        for row in table.rows[:200]:
            longest = max(longest, len(display(row[index], table)))
        widths.append(min(max(longest * 1.15 + 2, 8), 60))
    return widths


def _sheet(rows_xml: str, *, rtl: bool, frozen: bool, cols: str, extra: str = "") -> str:
    pane = (
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        if frozen
        else ""
    )
    direction = ' rightToLeft="1"' if rtl else ""
    view = f'<sheetView workbookViewId="0"{direction}>{pane}</sheetView>'
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetViews>{view}</sheetViews><sheetFormatPr defaultRowHeight="18"/>'
        f"{cols}<sheetData>{rows_xml}</sheetData>{extra}</worksheet>"
    )


def to_xlsx(table: Table) -> bytes:
    font = "Tahoma" if table.rtl else "Calibri"
    header = "".join(
        _cell(f"{column_name(i)}1", c.label, table, style=1) for i, c in enumerate(table.columns)
    )
    body = [f'<row r="1">{header}</row>']
    for r, row in enumerate(table.rows, start=2):
        cells = "".join(_cell(f"{column_name(i)}{r}", v, table) for i, v in enumerate(row))
        body.append(f'<row r="{r}">{cells}</row>')
    cols = (
        "<cols>"
        + "".join(
            f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>'
            for i, w in enumerate(_widths(table), start=1)
        )
        + "</cols>"
    )
    last = f"{column_name(max(len(table.columns) - 1, 0))}{max(len(table.rows) + 1, 1)}"
    data_sheet = _sheet(
        "".join(body),
        rtl=table.rtl,
        frozen=True,
        cols=cols,
        extra=f'<autoFilter ref="A1:{last}"/>' if table.columns else "",
    )
    fa = table.locale == "fa"
    about_rows = [
        ("عنوان" if fa else "Title", table.title),
        ("شرکت" if fa else "Company", table.company),
        ("منبع" if fa else "Source", table.source),
        ("تعداد ردیف‌ها" if fa else "Rows", len(table.rows)),
        (
            "ساخته‌شده در" if fa else "Generated",
            show_moment(table.generated_at.astimezone(TEHRAN), table.calendar),
        ),
        (
            "فیلترها" if fa else "Filters",
            json.dumps(table.filters, ensure_ascii=False) if table.filters else "",
        ),
        ("ساخته‌ی" if fa else "Made with", "Resana Hire Stack"),
    ]
    about_xml = "".join(
        f'<row r="{r}">{_cell(f"A{r}", k, table, style=4)}{_cell(f"B{r}", v, table, style=5)}</row>'
        for r, (k, v) in enumerate(about_rows, start=1)
    )
    about_sheet = _sheet(
        about_xml,
        rtl=table.rtl,
        frozen=False,
        cols='<cols><col min="1" max="1" width="22" customWidth="1"/><col min="2" max="2" width="60" customWidth="1"/></cols>',
    )
    names = ("داده‌ها", "درباره") if fa else ("Data", "About")
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="2"><numFmt numFmtId="164" formatCode="yyyy-mm-dd hh:mm"/>'
        '<numFmt numFmtId="165" formatCode="yyyy-mm-dd"/></numFmts>'
        f'<fonts count="2"><font><sz val="11"/><name val="{font}"/></font>'
        f'<font><b/><sz val="11"/><name val="{font}"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF3F2EF"/><bgColor indexed="64"/>'
        "</patternFill></fill></fills>"
        '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border><left/><right/><top/><bottom style="thin"><color rgb="FFD4D2CC"/></bottom>'
        "<diagonal/></border></borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'
        '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
        '<alignment wrapText="1" vertical="top"/></xf></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        "</styleSheet>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<bookViews><workbookView/></bookViews><sheets>"
        f'<sheet name="{_xml_text(names[0])}" sheetId="1" r:id="rId1"/>'
        f'<sheet name="{_xml_text(names[1])}" sheetId="2" r:id="rId2"/></sheets>'
        + (
            f'<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
            f"'{_xml_text(names[0])}'!$A$1:${column_name(max(len(table.columns) - 1, 0))}"
            f"${max(len(table.rows) + 1, 1)}</definedName></definedNames>"
            if table.columns
            else ""
        )
        + "</workbook>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )
    stamp = table.generated_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{_xml_text(table.title)}</dc:title><dc:creator>Resana</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{stamp}</dcterms:created>'
        "</cp:coreProperties>"
    )
    app = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>Resana Hire Stack</Application></Properties>"
    )
    types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        "</Types>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("docProps/core.xml", core)
        archive.writestr("docProps/app.xml", app)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        archive.writestr("xl/styles.xml", styles)
        archive.writestr("xl/worksheets/sheet1.xml", data_sheet)
        archive.writestr("xl/worksheets/sheet2.xml", about_sheet)
    return buffer.getvalue()


PDF_CSS = """
@page { size: A4 %(orientation)s; margin: 16mm 14mm 18mm;
  @bottom-left { content: "%(brand)s"; font-size: 8pt; color: #8A8FA3; }
  @bottom-right { content: counter(page) " / " counter(pages); font-size: 8pt; color: #8A8FA3; } }
@font-face { font-family: Vazirmatn; src: url('%(fa)s') format('woff2'); }
@font-face { font-family: Sora; src: url('%(en)s') format('woff2'); }
html { font-family: %(family)s; font-size: 8.5pt; color: #0B1020; line-height: 1.6; }
header { display: flex; justify-content: space-between; align-items: flex-end; gap: 12pt;
  padding-bottom: 8pt; margin-bottom: 10pt; border-bottom: 1px solid #E4E2DC; }
h1 { font-size: 15pt; font-weight: 700; margin: 0 0 2pt; letter-spacing: -0.01em; }
.meta { color: #5B6275; font-size: 8pt; }
.facts { text-align: end; color: #5B6275; font-size: 8pt; }
table { border-collapse: collapse; width: 100%%; }
thead { display: table-header-group; }
th { text-align: start; font-weight: 600; color: #3A4166; background: #F3F2EF;
  border-bottom: 1px solid #D4D2CC; padding: 5pt 6pt; }
td { padding: 4.5pt 6pt; border-bottom: 1px solid #EEECE8; vertical-align: top; }
tr:nth-child(even) td { background: #FAFAF8; }
td.num { font-variant-numeric: tabular-nums; }
.empty { padding: 24pt; text-align: center; color: #5B6275; }
"""


def pdf_html(table: Table) -> str:
    fa = table.locale == "fa"

    def shown(value: Any, numeric: bool) -> str:
        text = display(value, table)
        moment = isinstance(value, (datetime, date)) or (
            isinstance(value, str) and parse_moment(value) is not None
        )
        if fa and (numeric or moment):
            text = to_fa_digits(text)
        return html_lib.escape(text)

    head = "".join(f"<th>{html_lib.escape(c.label)}</th>" for c in table.columns)
    body = []
    for row in table.rows[:PDF_ROW_LIMIT]:
        cells = []
        for value in row:
            numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
            kind = ' class="num"' if numeric else ""
            cells.append(f"<td{kind}>{shown(value, numeric)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    count = len(table.rows)
    rows_text = f"{to_fa_digits(str(count))} ردیف" if fa else f"{count} rows"
    when = show_moment(table.generated_at.astimezone(TEHRAN), table.calendar)
    when = to_fa_digits(when) if fa else when
    empty = "چیزی برای نمایش نیست." if fa else "Nothing to show."
    table_html = (
        f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
        if table.rows
        else f'<p class="empty">{empty}</p>'
    )
    company = html_lib.escape(table.company)
    source = html_lib.escape(table.source)
    return (
        f'<!doctype html><html lang="{"fa" if fa else "en"}" dir="{"rtl" if fa else "ltr"}">'
        f'<head><meta charset="utf-8"><title>{html_lib.escape(table.title)}</title></head><body>'
        f"<header><div><h1>{html_lib.escape(table.title)}</h1>"
        f'<div class="meta">{company}{" · " if company and source else ""}{source}</div></div>'
        f'<div class="facts">{rows_text}<br>{html_lib.escape(when)}</div></header>'
        f"{table_html}</body></html>"
    )


def to_pdf(table: Table) -> bytes:
    from weasyprint import CSS, HTML

    css = CSS(
        string=PDF_CSS
        % {
            "orientation": "landscape" if len(table.columns) > 6 else "portrait",
            "fa": (FONTS / "Vazirmatn-Arabic.woff2").as_uri(),
            "en": (FONTS / "Sora-Latin.woff2").as_uri(),
            "family": "Vazirmatn, Sora, sans-serif" if table.rtl else "Sora, Vazirmatn, sans-serif",
            "brand": "Resana Hire Stack",
        }
    )
    return bytes(HTML(string=pdf_html(table), base_url=str(FONTS)).write_pdf(stylesheets=[css]))


def render(table: Table, fmt: str) -> bytes:
    if fmt == "xlsx":
        return to_xlsx(table)
    if fmt == "csv":
        return to_csv(table)
    if fmt == "pdf":
        return to_pdf(table)
    return to_json(table)
