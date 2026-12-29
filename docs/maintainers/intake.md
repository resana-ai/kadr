# Reviewing résumé evidence

Keep the applicant's original document available to the reviewer. An OCR match can send a pair to the review queue. A person decides whether to associate the profiles.

## From archive to application

The [intake worker](../../apps/intake/src/kadr_intake/handler.py) checks image signatures before accepting an archive entry. File extensions alone are insufficient. While a malware scan is pending, retry parsing the stored file by ID. Uploading again would restart the scan. If the wait budget is exhausted, the import row tells the operator to retry. An invalid PNG and a document without a usable contact each get their own [row error](../../apps/api/tests/integration/test_channels_and_sources.py).

A slow first file can stall the whole archive even when a second worker is free. The [queue tests](../../apps/intake/tests/test_zip_flow.py) exercise bounded preparation with ordered admission. The default permits two simultaneous preparations and a window of four files, including completed results waiting their turn. Setting parallelism to one keeps an entirely serial path. Candidate creation, duplicate checks and error rows follow the original archive order.

A personal file can be reused across applications carrying different grants. Scope the Core access request to both the authenticated organization and the application. [Intake, retries and downloads](../../apps/intake/tests/test_application_files.py) must recheck that association. The [API](../../apps/api/src/kadr_api/api/internal.py) serializes matching for a single opening. Redelivery after a committed import resumes a missing parse. A withdrawal followed by a new application replaces both the old reference and its grant together, even if Kafka delivers the new application first. Reject delayed writes against an obsolete CV or a closed application. See the [consent tests](../../apps/api/tests/integration/test_core_resume_access.py).

## Reading Persian documents

The [parser](../../apps/intake/src/kadr_intake/resume_fields.py) treats extracted phrases as tentative evidence. PDF text layers can omit joining marks, put labels after their values or put an entire date span first. Compare normalized forms of recognized labels only. Preserve the applicant's spelling and source punctuation. A dash inside a title belongs to that title. A damaged work heading can introduce only the adjacent record. Without a recognizable heading, require an independently repeated title. Require both role and period labels around a damaged employer label. Reverse numeral order only when the dates would otherwise be nonsensical.

The [document service](../../apps/platform/src/kadr_platform/services/documents.py) accepts a trailing plus sign from a right-to-left text layer but keeps the entire country code. A long ID must never yield a ten-digit substring. Only correct an earlier truncated international number when the full source line confirms that exact fault. Reversing a Persian mobile number requires a second direction cue and one standalone number. Leave a supplied number alone when the source line cannot confirm a correction. The [field tests](../../apps/intake/tests/test_resume_fields.py) cover these limits.

## Corroborating scans

[Contact recovery](../../apps/intake/src/kadr_intake/image_contacts.py) handles a single address near the top of an image that Core already parsed. It uses local fonts and the source pixels. Unsupported fonts disable the relevant comparison. It requires agreement across thresholds because thin strokes disappear and neighboring letters can touch. A tiny gap in an ink band can be bridged, but separate words cannot be joined to invent an address. The [raster tests](../../apps/intake/tests/test_image_contacts.py) render each glyph separately so host support for shaping does not change visual order.

- A local mobile number or a complete +98 number must match one typeface throughout. Use the height of the mandatory digit nine as a stable reference. Compare nearby complete font sizes separately to account for raster rounding.
- Check punctuation positions and one glyph per character. If letters touch, compare the entire known address. Preserve the domain. Only a digit-containing suffix warrants a visual substitution. A lowercase L elsewhere in the same typeface and line helps identify it, but layouts using one character model can make the same mistake. Decline ambiguous suffixes including an L beside a number.
- For a missing address, two English layouts must return one identical standalone address before the independent pixel comparison. Keep uncertain results available for review with the original. Do not query a contact directory or a model.

[Name and work recovery](../../apps/intake/src/kadr_intake/image_resume.py) keeps the original pages and supplied work records. For a missing name, first require a usable contact and a clearly separated, larger heading. A raw line pass is allowed only after an empty first reading. It cannot break a disagreement. Both readings must match. Check the initial lines for context and exclude job titles, department and employer banners. A lone role at the top after a dropped heading must stay a role.

An isolated Latin fragment in a Persian phrase can reflect a mid-word OCR language change. Preserve all-Latin titles and abbreviations. Require two agreeing layouts for any additional work record. If one field changes, its Persian remainder must still occur in that field, with the other field and dates unchanged. For a missing row, the visible employer must precede both original dates in order. Never infer a missing year. See the [image tests](../../apps/intake/tests/test_image_resume.py).

The [OCR runner](../../apps/intake/src/kadr_intake/ocr.py) accepts fixed language and layout combinations only. The executable is absolute, the re-encoded PNG arrives over stdin, the process has a two-second deadline and one OpenMP thread, and its environment contains no application credentials. The Ruff subprocess exception is scoped to this one module in [pyproject.toml](../../pyproject.toml). Review any added command, shell, executable or argument source there explicitly.

## Distinguishing people

The [matching service](../../apps/api/src/kadr_api/services/candidates.py) excludes disputed contacts from corroboration. A wrong digit can identify somebody else. Even a name and two matching OCR contacts need human review, including when a later structured submission is received. A new form or sourcing import retains its own contact despite a conflicting unreviewed scan. A repeated ZIP import can lack a parsed callback. Keep the earlier indexed text until a new page arrives.

When an eleven-digit local mobile consists only of Persian or Arabic digits and reads as two different valid numbers in opposite directions, the [reader](../../apps/platform/src/kadr_platform/services/documents.py) preserves the observed value and caps confidence at 0.60. This also applies to earlier pattern extractions when they pass through [intake](../../apps/intake/src/kadr_intake/resume_fields.py). Verify that number against the original before using it. The check leaves explicit country codes and Latin-digit numbers alone. It does not rewrite contacts saved before the change.

A name, city or familiar template heading alone cannot establish identity. A job title misread as a name still supplies just one fact. For a damaged work row, require role and employer within the same dated entry, allowing either reading direction. Preserve a boundary before the title. Require a surviving year on the correct side of the range and reject any different valid year. One uncertain letter can support review only with matching dates. Without employment evidence, only near-identical résumé texts warrant comparison. [Regression cases](../../apps/api/tests/unit/test_duplicate_evidence.py) include different layouts of the same role.

If one record has a job and the other is an unconfirmed scan without a structured work history, compare the dated row itself. The employer and role can appear in either order if both labels are present. Use their complete values. Shared template text must never override a contradictory year. Even an exact match here creates only a review suggestion.

## Recovering imports

Use **Recent imports → Refresh history → Problems** to compare the row number, file name and next step with the source. Download the issue report only to an approved location. Filenames may identify applicants. Treat an uncertain save as unresolved and inspect the job's applications before submitting another copy. Check an uncertain name, contact or employment period against the original before making a decision. An anonymous review never offers the reviewer a shortcut to the original.

The [spreadsheet form](../../apps/web/src/components/imports/import-wizard.tsx) discards a stale preview when the selected job, file or format changes. Preview calls do not request an idempotency receipt. After an interrupted submission the form retains one request key and the existing upload ID for a retry in that view. Choosing a new file, changing the mapping or leaving the page changes the submission. Review the history before resubmitting after a session or page change.

The [archive client](../../packages/py-common/src/kadr_common/platform.py) requires the exact Kadr file, product and organization. It checks scan state, requests a service ticket and uses the signed content path on the configured Core server. Only the short-lived ticket parameters accompany that read. Core may explicitly report that scanning is disabled. That result carries no assurance of a clean scan. A pending scan has a bounded wait. A blocked document must be replaced.

The [internal API](../../apps/api/src/kadr_api/api/internal.py) commits the ZIP application and parsed data together for the current worker. The batch stores row numbers so a redelivery can recognize a committed entry even when the response was lost. This protects admission within one immutable archive and one batch. Redelivery can still repeat file preparation and storage. A new batch has its own receipts. Update the API before the worker. A worker talking to an older API can use the previous two-request fallback, which lacks atomic admission.

The [history API](../../apps/api/src/kadr_api/api/v1/org_tools.py) reports the number of stored issues. A ZIP summary contains up to 200 issues. The [import screen](../../apps/web/src/components/imports/import-issues.tsx) shows 20 at a time and requests the authorized batch detail for the full report. Earlier imports may have permanently lost rows beyond the old reporting limit. Reconcile those imports against the source archive. Entry numbers omit directories, macOS resource folders and common hidden metadata files. An archive limit is a separate warning. The total covers attempted entries. The reported success count represents processed entries, including matches to existing profiles.

For unfamiliar work-history layouts the reader accepts role, employer and date labels in a consistent order under an explicit work heading. It never joins those labels across pages. A date-first scanned row needs the same dates, full employer and role together, corroborated by two readings. The original text and manually supplied fields remain available. A failed optional name read leaves confirmed work history intact. [Review indicators](../../apps/web/src/components/candidates/resume-review.tsx) show which visible details need checking.

### Verification pending

Rerun the [transaction and replay tests](../../apps/api/tests/integration/test_zip_receipts.py), [CSV tests](../../apps/api/tests/integration/test_csv_imports.py), [reader tests](../../apps/intake/tests/test_application_files.py), [worker tests](../../apps/intake/tests/test_zip_flow.py), [field tests](../../apps/intake/tests/test_resume_fields.py) and [raster tests](../../apps/intake/tests/test_image_resume.py) in private OpenSandbox. Include the end-to-end ZIP, rejected résumé and identity visibility checks. Run the web tests for the wizard, reports, field warnings and message catalogues, then compare English and Persian layouts with real signed-in reviewers. Re-measure a fresh 300-document corpus under load. Record field-level error rates separately for scans, missed and incorrect duplicate suggestions, worker failures and admissions by two minutes. The source changes do not establish a new quality or timing result.

## رسیدگی به مشکلات ورود رزومه‌ها

اگر شمارهٔ همراه با ارقام فارسی یا عربی در دو جهت، دو شمارهٔ معتبر و متفاوت بسازد، تا بررسی اصل رزومه از آن برای تماس استفاده نمی‌شود. هنگام بررسی تکراری بودن دو پرونده، نام شرکت و عنوان شغل باید در یک ردیف زمان‌دار دیده شوند. شباهت ظاهر یا متن ثابت رزومه‌ها نمی‌تواند اختلاف تاریخ‌ها را برطرف کند. تطبیق این ردیف فقط برای پیشنهاد بررسی است و باعث ادغام خودکار نمی‌شود.

در «فایل‌های اخیر» ابتدا «به‌روزرسانی سوابق» و سپس «مشکل‌ها» را باز کنید. شمارهٔ ردیف، نام فایل و اقدام پیشنهادی را با اصل فایل بسنجید. نام فایل ممکن است هویت متقاضی را مشخص کند. گزارش CSV را فقط در محل مجاز نگه دارید. اگر ذخیره شدن تأیید نشد، پیش از ارسال دوباره درخواست‌های همان موقعیت را ببینید. نام، راه تماس و سابقهٔ کاری نامطمئن را پیش از تماس یا تصمیم‌گیری با اصل رزومه تطبیق دهید. در بررسی بی‌نام دسترسی مستقیم به فایل اصلی داده نمی‌شود.

با تغییر فایل، موقعیت یا قالب، پیش‌نمایش قبلی کنار گذاشته می‌شود. در صورت قطع پاسخ، تلاش دوباره در همان صفحه برای همان اطلاعات از شناسهٔ بارگذاری و کلید درخواست قبلی استفاده می‌کند. انتخاب فایل تازه، تغییر تطبیق ستون‌ها یا خروج از صفحه درخواست مستقلی ایجاد می‌کند. پس از بازگشت، ابتدا سوابق را بررسی کنید.

پیش از خواندن ZIP، سازمان، محصول و شناسهٔ فایل کنترل می‌شوند. فقط مجوز کوتاه‌مدت روی مسیر سرور تنظیم‌شدهٔ Core به کار می‌رود. اگر اسکن غیرفعال باشد، سلامت فایل تأیید نشده است. برای اسکن معلق مدت محدودی صبر می‌کنیم. فایل مسدودشده باید با نسخهٔ سالم جایگزین شود.

در نسخهٔ جدید، ذخیرهٔ درخواست و داده‌های خوانده‌شده در یک تراکنش انجام می‌شود. رسید هر ردیف فقط در همان بسته معتبر است. در تحویل دوباره احتمال پردازش و ذخیرهٔ مجدد فایل وجود دارد. ابتدا API و سپس پردازشگر را به‌روز کنید. در نسخهٔ قدیمی دو درخواست جداگانه فرستاده می‌شود و ذخیرهٔ هم‌زمان تضمین ندارد. خلاصهٔ ZIP حداکثر ۲۰۰ مشکل دارد و صفحه هر بار ۲۰ مورد را نشان می‌دهد. گزارش کامل با بررسی دوبارهٔ دسترسی دریافت می‌شود. خطاهایی که در نسخهٔ قبلی ثبت نشده‌اند بازیابی نمی‌شوند. پوشه‌ها و فایل‌های جانبی رایج در شماره‌گذاری نمی‌آیند. تعداد موارد پردازش‌شده شامل تطبیق با پرونده‌های موجود هم می‌شود.

در سابقهٔ کاری، سمت، کارفرما و تاریخ باید در همان صفحه کنار هم باشند. برای ردیف اسکن‌شده‌ای که با تاریخ شروع می‌شود، دو خوانش مستقل باید با متن همان ردیف هم‌خوانی داشته باشند. خطای خواندن نام نباید سابقهٔ تأییدشده را حذف کند. پیش از تأیید کیفیت، آزمون‌های تراکنش، نمایش دو زبانه، ورود فایل و یک نمونهٔ تازه با ۳۰۰ رزومه زیر بار واقعی در OpenSandbox باید اجرا شوند. کیفیت خواندن اسکن‌ها، خطاهای تشخیص تکرار و تعداد درخواست‌های آماده پس از دو دقیقه را جداگانه ثبت کنید.

### Mixed direction in employment periods

Some RTL text layers move the Persian range separator after both years. The [history parser](../../apps/intake/src/kadr_intake/resume_fields.py) handles this order only for a pipe-separated job under a work heading and a complete pair of Persian or Arabic digit groups. The observed second group must be outside both known calendars, and reversing that group must yield a valid start in the same calendar as the end. The ordinary period bound still applies. The parser leaves the raw page untouched, preserves any supplied field and gives a recovered history a review-level confidence. It does not use this rule to infer a date from a scan. [Tests](../../apps/intake/tests/test_resume_fields.py) cover mixed scripts, ambiguous years, mixed calendars and non-work sections.

### Job titles lost between labeled rows

The [scan recovery](../../apps/intake/src/kadr_intake/image_resume.py) checks the nearby physical rows when a work section lists one employer and a date range without a role. If the employer comes first, match its own label, confirm the range independently on the date row and read the role at two scales. Disagreement or an unlabeled role leaves the field for manual input. A new alignment offset also requires an independent date check. Never recover a single company from an incomplete section containing several employer labels. The [image regressions](../../apps/intake/tests/test_image_resume.py) include both orderings, conflicting roles, incomplete sections and displaced lines.

اگر در بخش سابقهٔ کاری عنوان شغل از بین رفته باشد، نام کارفرما و دورهٔ همکاری به‌تنهایی برای تکمیل سابقه کافی نیستند. خوانش سطر عنوان در دو اندازه باید با هم سازگار باشد. وقتی نام کارفرما پیش از عنوان آمده یا محل سطر جابه‌جا شده، تاریخ را هم جداگانه بررسی می‌کنیم. در صورت مغایرت، تکمیل اطلاعات به بازبین واگذار می‌شود.

### One damaged year in a scanned work period

A three- or five-digit fragment in a single work entry can prompt two new readings of the page at different segmentation settings. Both must return the same valid range, section heading, title, employer and column order. The formats eligible for this check use explicit columns, three consecutive labeled fields or one sentence with a single employer and date separator. The original full year must agree exactly. The fragment may differ by one inserted or dropped digit. An extra work row in that section, a changed year, a conflicting company or a missing reading leaves the period for manual review. The [reader](../../apps/intake/src/kadr_intake/image_resume.py) keeps a match at 0.45 confidence. It never changes a date a person entered. See the [positive and negative examples](../../apps/intake/tests/test_image_resume.py).

اگر یک رقم از سال در سطر سابقه کم یا به آن اضافه شده باشد، دو خوانش تازه باید در عنوان بخش، سمت، نام کارفرما، ترتیب ستون‌ها و هر دو سال هم‌نظر باشند. سال سالم باید دقیقاً همان سال متن اولیه باشد. در صورت اختلاف یا وجود سطر شغلی دیگر، بررسی به کاربر واگذار می‌شود. این پیشنهاد با اطمینان پایین ثبت می‌شود و مقدار واردشده توسط کاربر را تغییر نمی‌دهد.


### A missing heading on a single scanned work entry

The [layout reader](../../apps/intake/src/kadr_intake/work_strip.py) can use the physical rows above one intact work entry. It requires two separate OCR readings of the same heading, employer, role and dates. The adjacent block must match the text already on the page. A second employer, an unrelated section, a conflicting name or an unreadable confirmation leaves the record for a person to review. The reader keeps the original document and assigns the suggested entry a confidence of 0.45. See the [scan tests](../../apps/intake/tests/test_work_strip.py).

A single scanned line can carry all three labels. It must have a title, an employer and dates, each with a complete value, separated by two matching delimiters. Labels on either side of their values can occur in any order. A repeated label or an incomplete year leaves the suggestion empty. Both image readings must still confirm an explicit work heading and agree on every field.

If OCR merges or skips a line, the physical crop can be one row off. Reposition it once, only when the crop ends at a recognizable work heading or contains the exact job followed by a section break. A heading in the overlap must still match after repositioning. Two complete readings of the adjusted crop must confirm the same information. See the [alignment cases](../../apps/intake/tests/test_work_strip.py).

[Duplicate review](../../apps/api/src/kadr_api/services/candidates.py) accepts a date-first row only when the structured source agrees on the whole employer, role and year pair and there is independent identity evidence. The result is a review suggestion. It cannot join records or open a contact channel on its own.

اگر عنوان یک سابقهٔ کاری در تصویر خوانا نباشد، دو خوانش مستقل از همان بخش باید در عنوان بخش، نام کارفرما، سمت و تاریخ‌ها با هم و با سطر اصلی سازگار باشند. اگر کارفرمای دیگری یا دادهٔ متناقضی دیده شود، بررسی به کاربر واگذار می‌شود. سند اصلی حفظ می‌شود و سابقهٔ پیشنهادی با اطمینان ۰٫۴۵ نمایش داده می‌شود.

در یک سطر اسکن‌شده، سمت، کارفرما و تاریخ‌ها می‌توانند به هر ترتیبی بیایند. هر سه برچسب باید مقدار کامل داشته باشند و با دو جداکنندهٔ یکسان از هم جدا شوند. برچسب تکراری یا سال ناقص مانع پیشنهاد می‌شود. در هر دو خوانش تصویر همچنان باید عنوان بخش سوابق کاری و همهٔ مقادیر تأیید شوند.

گاهی ادغام یا حذف یک سطر در تشخیص متن، محل برش تصویر را یک سطر جابه‌جا می‌کند. اصلاح محل برش فقط یک بار و تنها با دیدن عنوان روشن سوابق کار در پایان برش یا دیدن همان شغل پیش از عنوان بخش بعدی انجام می‌شود. عنوان قبلی باید حفظ شود و دو خوانش کامل برش تازه باید با هم هم‌خوان باشند.

وقتی سطر سابقه با تاریخ شروع می‌شود، نام کارفرما، سمت و هر دو سال باید با سابقهٔ ساخت‌یافته هم‌خوانی داشته باشند و نشانهٔ مستقلی برای هویت وجود داشته باشد. این نتیجه فقط برای بررسی پیشنهاد می‌شود و باعث ادغام پرونده‌ها یا برقراری تماس نمی‌شود.


### Scanned columns and separate heading checks

A spaced hyphen or en dash can separate a job's three columns when both separators match. A hyphen inside a company name stays part of that name. For a duplicate suggestion based on these columns, Kadr accepts the year range in the first or last column. A recognizable work heading and an exact match on both years, company, role and candidate name are required. The suggestion goes to a human reviewer. See the [duplicate evidence tests](../../apps/api/tests/unit/test_duplicate_evidence.py).

When the number of visible lines and text lines differs, a combined crop may return no text or the original job with an unreadable header. The [reader](../../apps/intake/src/kadr_intake/work_strip.py) can check the heading and entry separately in the same physical area. Each must be read twice in different modes. Both readings must match, and the complete job must also match the original scan. A conflicting date or company, a recognized unrelated section or an extra job stops recovery. The original page and contact details stay unchanged.

اگر دو جداکننده یکسان باشند، خط تیره‌ای که در دو سوی آن فاصله باشد سه ستون سابقه را از هم جدا می‌کند. خط تیرهٔ داخل نام شرکت جزئی از نام باقی می‌ماند. بازهٔ زمانی می‌تواند در ستون اول یا آخر باشد. برای پیشنهاد بررسی تکراری بودن یک درخواست، وجود عنوان روشن سابقهٔ کاری و تطابق هر دو سال، شرکت، سمت و نام متقاضی لازم است. بررسی نهایی با کاربر است.

اگر تعداد سطرهای تصویر و متن یکسان نباشد، ممکن است برش مشترک خالی باشد یا عنوان بخش خوانده نشود. در این حالت عنوان و سابقه در همان ناحیه جداگانه و هرکدام دوبار خوانده می‌شوند. هر دو خوانش باید یکسان باشند و سابقهٔ کامل هم باید با متن اصلی مطابقت داشته باشد. اختلاف تاریخ یا شرکت، عنوان بخش نامرتبط یا وجود شغل دیگر بازیابی را متوقف می‌کند. متن اصلی و اطلاعات تماس تغییر نمی‌کنند.

### A short year on a scanned résumé

The [scan reader](../../apps/intake/src/kadr_intake/image_resume.py) may recover a short year only when the original scan identifies a single job with its title, employer, heading and one complete year. Two further readings must agree on both four-digit years and the original field order. A one- or two-digit fragment must match the start or end of that same year. Kadr never supplies the missing digits from the current year or another person's record. The [period tests](../../apps/intake/tests/test_scan_period.py) cover dates in either column, labels, interrupted readings and conflicting evidence.

For older profiles whose text retains a complete labeled job, [duplicate review](../../apps/api/src/kadr_api/services/candidates.py) also accepts the dates in the first or middle column. This path requires an unverified scan, the same name, explicit work heading, title, employer and both years, with exactly one entry and consistent separators. It can put a pair in the review queue. The [database tests](../../apps/api/tests/integration/test_namesake_review.py) verify that the records stay separate and a dismissed pair stays closed.

### سال ناقص در تصویر رزومه

برای بازیابی سال ناقص، خوانش نخست باید عنوان بخش سوابق، سمت، کارفرما و یک سال کامل را برای یک سابقه نشان دهد. دو خوانش دیگر باید هر دو سال چهاررقمی را با همان ترتیب و مشخصات تأیید کنند. اگر فقط یک یا دو رقم خوانا باشد، این رقم‌ها باید با آغاز یا پایان همان سال مطابقت داشته باشند. کادر سال را از روی تاریخ امروز یا پروندهٔ فرد دیگری حدس نمی‌زند.

اگر در متن یک پروندهٔ قدیمی تاریخ‌ها در ستون اول یا میانی آمده باشند، کادر برای پیشنهاد بررسی تکراری بودن، نام، عنوان بخش سوابق، هر دو سال، سمت و کارفرما را تطبیق می‌دهد. برچسب‌ها باید کامل باشند و جداکننده‌ها یکسان. این پیشنهاد پرونده‌ها را ادغام نمی‌کند و پس از رد شدن دوباره باز نمی‌شود.

### Wrapped Persian employment dates in a PDF

Some PDF text layers put the first column delimiter at the start of an employment row and attach a complete year range to the title. The [employment reader](../../apps/intake/src/kadr_intake/resume_fields.py) recognizes this arrangement only immediately below an explicit work-history heading. The employer and title must be distinct Persian text and both years must be legible and valid. The parser leaves incomplete dates, mixed columns and scanned pages for review. These rules add no permission to contact a person or merge records. See the [layout regressions](../../apps/intake/tests/test_resume_fields.py).

گاهی در لایهٔ متنی پروندهٔ PDF، جداکنندهٔ ستون تاریخ در ابتدای سطر و دو سال کامل در انتهای سمت قرار می‌گیرند. تنها زیر عنوان روشن سابقهٔ کار، با نام کارفرما و سمت متفاوت به فارسی و دو سال معتبر، این چیدمان خوانده می‌شود. سال ناقص، ستون‌های درهم و تصویر اسکن‌شده همچنان به بررسی نیاز دارند. این قاعده مجوز تماس با فرد یا ادغام پرونده‌ها را تغییر نمی‌دهد.

### One lost label in a scanned employment record

If an image contains one job and OCR drops either its employer or title line, the [scan reader](../../apps/intake/src/kadr_intake/image_resume.py) checks the heading, surviving field and period against a crop of the same section. Two scales of an isolated line must agree on the missing label and value. For a missing employer, the separate period line must also match both years. Conflicting employers, multiple jobs and an employer that matches the person or role stop recovery. Kadr keeps the original page and contact fields intact and marks a recovered entry for review. See the [two line orders and rejection cases](../../apps/intake/tests/test_missing_employer.py).

اگر تصویر تنها یک سابقهٔ کار داشته باشد و سطر کارفرما یا سمت در خوانش نخست جا بیفتد، کادر عنوان بخش، سطر باقی‌مانده و بازهٔ زمانی را دوباره در همان بخش بررسی می‌کند. برچسب و مقدار سطر گمشده باید در دو بزرگ‌نمایی یکسان باشند. برای بازیابی کارفرما، هر دو سال باید با خوانش جداگانهٔ سطر تاریخ هم مطابقت داشته باشند. چند سابقه، اختلاف نام کارفرما یا یکسان بودن آن با نام فرد یا سمت، بازیابی را متوقف می‌کند. متن اصلی و اطلاعات تماس دست‌نخورده می‌مانند و سابقهٔ بازیابی‌شده نیاز به بررسی دارد.

### When a scanned section starts on an unexpected line

The [work reader](../../apps/intake/src/kadr_intake/work_strip.py) can adjust a crop by one line if it sees the exact title and employer on two labeled lines under a short heading. A complete new reading must include both years. If the heading disappears from a combined reading, the reader isolates it above the same job. An empty first reading can trigger a second scale and segmentation mode, but two readings still have to agree on an explicit work heading and two on the entire job. A recognizable education or project heading, a different employer or an extra job stops this step. The [tests](../../apps/intake/tests/test_work_strip.py) cover both label orders and require the original text and contact details to remain intact.

The [name reader](../../apps/intake/src/kadr_intake/image_resume.py) can inspect a distinct top line when a single page has a contact, a clear work entry or labeled period and no usable applicant name. Outside its usual header context it requires an explicit name label and the same full name on two readings. It leaves a supplied name intact. A recovered name is still a suggestion. See the [name and field tests](../../apps/intake/tests/test_image_resume.py).

For [duplicate review](../../apps/api/src/kadr_api/services/candidates.py), one damaged year can support an existing partial-date rule only if it is compatible with the other record. The other year must match exactly. A different valid year, a conflicting fragment or an employer identical to the person or title disqualifies this signal. The rule cannot fill in a missing date or combine two people.

### جابه‌جایی نخستین سطر سابقه در تصویر

اگر عنوان شغل و نام کارفرما در دو سطر برچسب‌دار با متن اصلی یکسان باشند، کادر می‌تواند محل برش را یک سطر اصلاح کند. هر دو سال باید در برش کامل دیده شوند. اگر عنوان بخش در خوانش مشترک ناپدید شود، همان سطر بالای شغل جداگانه خوانده می‌شود. دو خوانش باید روی عنوان روشن سابقهٔ کار و دو خوانش دیگر روی همهٔ داده‌های شغل توافق داشته باشند. عنوان بخش آموزشی یا پروژه، اختلاف نام کارفرما یا وجود شغل دوم مانع بازیابی می‌شود.

در تصویر تک‌صفحه‌ای که راه تماس و سابقه یا بازهٔ برچسب‌دار دارد ولی نام متقاضی خوانده نشده است، کادر می‌تواند سطر نخست برجسته را بررسی کند. در این حالت برچسب نام و نام کامل باید در دو خوانش یکسان باشند. نام ثبت‌شده جایگزین نمی‌شود و نام بازیابی‌شده تنها برای بازبینی پیشنهاد می‌شود.

برای بررسی تکراری بودن پرونده، سال آسیب‌دیده باید با سابقهٔ دیگر سازگار باشد و سال سالم دقیقاً مطابقت داشته باشد. اختلاف سال معتبر، ناسازگاری رقم‌های مانده یا یکسان بودن نام کارفرما با نام متقاضی یا سمت، این نشانه را رد می‌کند. این قاعده سال گمشده را کامل نمی‌کند و دو پرونده را ادغام نمی‌کند.

### When a text layer separates a date from the rest of the line

A right-to-left document can put the end of a date range on a line of its own. The [text reader](../../apps/intake/src/kadr_intake/resume_fields.py) can recover this range directly below a work heading when one row labels the period, role and employer and the following line contains only the detached year. The range must use one digit family. Both groups of digits must be invalid years in their original order and form an increasing, valid interval when read in reverse. The next section or the end of the page must follow immediately. The reader leaves the original page intact and keeps the proposed job available for review. These [regressions](../../apps/intake/tests/test_resume_fields.py) include mixed separators, ambiguous years and unrelated numbers.

### وقتی سال پایان در لایهٔ متن به خط بعد می‌افتد

در سند راست‌به‌چپ ممکن است سال پایان در سطری جدا بیفتد. درست پس از عنوان سوابق کاری، یک سطر باید برچسب‌های بازه، سمت و کارفرما را داشته باشد و در سطر بعد تنها سال پایان آمده باشد. رقم‌ها باید همگی از یک نوع باشند. هر دو سال باید در ترتیب اصلی نامعتبر باشند و پس از وارونه‌خوانی، بازه‌ای معتبر و صعودی بسازند. پس از آن باید بی‌درنگ بخش بعدی یا پایان صفحه بیاید. متن اصلی صفحه دست‌نخورده می‌ماند و سابقه برای بازبینی پیشنهاد می‌شود. این بازیابی در بازشناسی نوری تصویر به کار نمی‌رود.

### When a scan loses the heading or leaves a line blank

Matching line counts in the scan and the first text pass can still hide a lost heading. For three adjacent labeled lines, the [strip reader](../../apps/intake/src/kadr_intake/work_strip.py) checks the complete job against the first pass before reading the preceding band on its own. Two readings must identify the same work heading. Two more must agree on the role, employer and dates. The suggestion retains confidence 0.45. A conflicting field, another job or an education heading stops this recovery. See the [aligned page tests](../../apps/intake/tests/test_work_strip.py).

When a role or employer line is entirely missing from a scan, the [image reader](../../apps/intake/src/kadr_intake/image_resume.py) may retry an empty first reading of the isolated line at 1.4× with different segmentation. A nonempty disagreement stops the recovery. The section heading, retained field and period must still match the page. The recovered field needs an explicit label and confirmation at twice the original scale. The [employer tests](../../apps/intake/tests/test_missing_employer.py) cover either field order, conflicting readings, timeouts and missing labels. A proposed history cannot verify contact information.

### وقتی عنوان بخش یا یک خط از تصویر خوانده نمی‌شود

گاهی تعداد سطرهای تصویر و متن برابر است اما عنوان سابقهٔ کار در متن نیامده است. اگر سمت، کارفرما و تاریخ‌ها در سه سطر برچسب‌دار با خوانش اولیه یکسان باشند، سطر بالای آن‌ها جداگانه بررسی می‌شود. دو خوانش باید عنوان یکسانی برای بخش سوابق بدهند و دو خوانش دیگر همهٔ اطلاعات شغل را تأیید کنند. درجهٔ اطمینان پیشنهاد ۰٫۴۵ است. اختلاف داده، شغل دوم یا عنوان بخش آموزشی، بازیابی را متوقف می‌کند.

اگر یک سطر در خوانش جداگانه کاملاً خالی باشد، کادر می‌تواند همان سطر را یک بار با بزرگ‌نمایی ۱٫۴ برابر و روش دیگری برای تشخیص متن بخواند. پاسخ غیرخالی ناسازگار پذیرفته نمی‌شود. عنوان بخش، دادهٔ باقی‌مانده و بازهٔ زمانی باید با متن اصلی همخوان باشند. برای مقدار بازیابی‌شده، برچسب روشن و تأیید در بزرگ‌نمایی دو برابر لازم است. این پیشنهاد راه تماس را تأیید نمی‌کند.

### Locating a work heading after a line-count error

A scan can have all four job values in the first text pass and still lack a readable work heading. If OCR joined nearby lines or omitted one, counting back from the bottom of the page can point at the wrong row. The [strip reader](../../apps/intake/src/kadr_intake/work_strip.py) can check a window of two lines either side of that position. It requires a single plausible block of adjacent, similarly sized lines with a shorter heading. Competing regions and conflicting employment details stop the recovery.

The heading has to read as the same recognized work section twice. Two separate readings of the entry at different scales must then reproduce the original title, employer and both complete years. The result remains an OCR suggestion at confidence 0.45. It never authorizes contact or an automatic merge. The [alignment regressions](../../apps/intake/tests/test_work_strip.py) cover shifts in either direction, courses, extra rows and failed confirmations.

### یافتن عنوان شغل پس از خطا در شمارش سطرها

ممکن است هر چهار مقدار سابقه در خوانش اول موجود باشد اما عنوان بخش روشن نباشد. اگر دو سطر به هم بچسبند یا یک سطر حذف شود، شمارش از پایین صفحه جای عنوان را اشتباه نشان می‌دهد. کادر تا دو سطر بالاتر و پایین‌تر را بررسی می‌کند. تنها یک گروه از سطرهای متوالی با ارتفاع نزدیک به هم و عنوان کوتاه‌تر پذیرفتنی است. وجود دو گروه محتمل یا ناسازگاری در اطلاعات شغلی بازیابی را متوقف می‌کند.

عنوان بخش سابقهٔ کار باید در دو خوانش یکسان باشد. در دو خوانش جداگانه با بزرگ‌نمایی متفاوت نیز باید سمت، کارفرما و هر دو سال کامل با متن اولیه برابر باشند. نتیجه با درجهٔ اطمینان ۰٫۴۵ برای بازبینی ثبت می‌شود و مجوز تماس یا ادغام خودکار نمی‌دهد.

### Confirming printed years in a right-to-left job row

An OCR engine reading Persian can drop part of an ASCII year. The [calendar reader](../../apps/intake/src/kadr_intake/scan_period.py) handles date-first columns when a second page reading repeats the same work heading, job, company, complete year and incomplete year. In that layout a printed range can appear at the right edge with the end year on the left.

The reader checks nearby raster lines for a single pair of four-digit groups. It requires the same complete line from an isolated Persian reading. The shapes of all eight Latin digits and two independent English OCR passes over the interval must agree, including their order in the image. The calendar must be consistent and every previously read digit must still fit. A second likely interval, contradictory text, poor resolution or a timeout leaves the history unresolved. [Regression examples](../../apps/intake/tests/test_scan_period.py) include visually similar dates from other rows. Missing years are never filled from a potential duplicate's profile.

### تأیید سال‌های چاپ‌شده در سطر راست‌به‌چپ

هنگام خواندن متن فارسی ممکن است بخشی از سال با رقم‌های لاتین از دست برود. اگر تاریخ ستون اول باشد، خوانش دوم صفحه باید همان عنوان بخش، سمت، کارفرما، سال کامل و بخش خوانده‌شده از سال دیگر را نشان دهد. در این چیدمان ممکن است بازه کنار لبهٔ راست تصویر باشد و سال پایان در سمت چپ دیده شود.

تنها یک بازه با دو گروه چهاررقمی پذیرفتنی است. خوانش فارسی سطر جداشده باید با همان سطر در صفحه برابر باشد. شکل هر هشت رقم و دو خوانش انگلیسی در اندازه‌های مختلف باید بر مقدار و ترتیب رقم‌ها گواهی دهند. تقویم و همهٔ رقم‌های پیشین نیز باید سازگار بمانند. اگر بازهٔ دیگری دیده شود، متن ناسازگار باشد، کیفیت کافی نباشد یا مهلت خواندن تمام شود، بازه برای بررسی باقی می‌ماند. سال گمشده از پروندهٔ مشابه برداشته نمی‌شود.

### A detached end year in a right-to-left text layer

Some PDF readers attach the Persian range separator to the first year, put the date label after it, then put the second year on a line of its own. The [text reader](../../apps/intake/src/kadr_intake/resume_fields.py) can rejoin two four-digit ASCII years only when the row follows a work heading, the other two columns explicitly label a distinct role and employer, and the following line ends the section or page. The end year must be later and in the same calendar. The [tests](../../apps/intake/tests/test_resume_fields.py) include mixed digits, a standalone year from another page, a second role and conflicting labels. OCR results and manually supplied fields are outside this recovery path.

### سال پایانی جداشده در متن راست‌به‌چپ

گاه در لایهٔ متنی پی‌دی‌اف، «تا» به سال آغاز می‌چسبد، برچسب زمان پس از آن می‌آید و سال پایان در سطر بعد می‌افتد. کادر تنها وقتی این دو سال چهاررقمی لاتین را به هم وصل می‌کند که سطر بلافاصله پس از عنوان سابقهٔ کار آمده باشد، دو ستون دیگر سمت و کارفرمای متمایز با برچسب روشن داشته باشند و سطر سال پایان آخرین سطر بخش یا صفحه باشد. سال پایان باید در همان تقویم و بعد از سال آغاز باشد. این بررسی در خوانش تصویر انجام نمی‌شود و دادهٔ دستی را تغییر نمی‌دهد.

### Confirming sparse image readings

The [work section reader](../../apps/intake/src/kadr_intake/work_strip.py) can repeat a sparse reading at the original resolution if the enlarged reading contains only an ordered subset of the same three labeled lines. The new reading must reproduce all three lines exactly. A changed label or a line in another order ends that attempt.

When a section crop shows only the work heading and dates, the [image reader](../../apps/intake/src/kadr_intake/image_resume.py) can check the two intervening rows separately. Both the retained line and the missing value need confirmation at two sizes. The visible role or employer must match the page reading and the dates need their own matching crop. Ambiguous placement, a conflicting date or an education heading keeps the history unresolved.

On a scan that already has a contact, a damaged work period can still leave enough context to check a large name at the top. The reader requires a labeled name confirmed by separate readings. A competing name, role or company disqualifies the result. The contact remains subject to review and none of these corrections authorizes a merge.

### تأیید خوانش ناقص تصویر

اگر در خوانش بزرگ‌شده بخشی از سه سطر برچسب‌دار با همان ترتیب قبلی دیده شود، کادر یک بار دیگر بخش سابقه را در اندازهٔ اصلی می‌خواند. هر سه سطر باید دقیقاً تکرار شوند. تغییر برچسب یا ترتیب سطرها این بررسی را متوقف می‌کند.

گاهی در خوانش یک‌جای بخش سابقه فقط عنوان و بازهٔ زمانی باقی می‌ماند. در این حالت کادر دو سطر میان آن‌ها را در دو اندازه می‌خواند. سطر باقی‌مانده باید با متن صفحه یکسان باشد و مقدار گمشده نیز در هر دو خوانش تأیید شود. تاریخ‌ها جداگانه بررسی می‌شوند. جای نامشخص سطر، تاریخ ناسازگار یا عنوان تحصیلات باعث می‌شود سابقه برای بازبینی بماند.

اگر رزومه راه تماس داشته باشد ولی بازهٔ اشتغال ناقص خوانده شود، می‌توان نام درشت بالای صفحه را جداگانه بررسی کرد. نام باید برچسب روشن داشته باشد و در چند خوانش یکسان باشد. نام دیگری در صفحه یا تداخل با سمت یا کارفرما مانع پذیرش می‌شود. اطلاعات تماس همچنان نیاز به بازبینی دارد و این اصلاح‌ها مجوز ادغام پرونده‌ها را نمی‌دهند.

### Reading columns on scanned pages

When OCR mistakes printed dots for punctuation or single digits, the [date reader](../../apps/intake/src/kadr_intake/scan_period.py) can check a Persian work row with the dates on the right. It first straightens a small tilt if that clearly separates the lines. It needs two distinct, aligned dots in the image, matching text from the role and employer cells, a unique visual reading of both years, and independent agreement from two readings of the date crop. A conflicting year, mixed section or ambiguous column leaves the row unresolved. The original page text stays intact.

If the first section crop and its heading both read as empty, the [section reader](../../apps/intake/src/kadr_intake/work_strip.py) can check a single nearby region. Both its heading and complete entry must repeat. The [header reader](../../apps/intake/src/kadr_intake/image_resume.py) can also check a large, explicitly labeled name above a corroborated contact block. These are low-confidence suggestions for review. They do not confirm a contact, authorize outreach or join records.

### خواندن ستون‌ها در تصویر رزومه

گاهی تشخیص متن، نقطه‌های میان ستون‌ها را رقم یا نشانه می‌خواند. در ردیف فارسی که بازهٔ کار در سمت راست است، کادر ابتدا کجی جزئی تصویر را در صورتی اصلاح می‌کند که سطرها واضح‌تر شوند. دو نقطهٔ هم‌تراز باید در خود تصویر پیدا شوند و خوانش جداگانهٔ سمت و کارفرما باید با متن ردیف یکی باشد. شکل رقم‌ها باید تنها یک بازه نشان دهد و دو خوانش جداگانه از تصویر تاریخ‌ها آن را تأیید کنند. اگر سال‌ها ناسازگار باشند یا مرز بخش یا ستون‌ها روشن نباشد، ردیف برای بازبینی می‌ماند. متن اصلی صفحه تغییر نمی‌کند.

اگر هم برش بخش سابقه و هم عنوان آن خالی خوانده شوند، کادر تنها یک ناحیهٔ نزدیک را بررسی می‌کند. عنوان و تمام اطلاعات ردیف باید در خوانش‌های جداگانه تکرار شوند. نام درشت و برچسب‌دار بالای اطلاعات تماس نیز با شواهد جداگانه بررسی می‌شود. این خوانش‌ها با اطمینان پایین برای بازبینی پیشنهاد می‌شوند. نه اطلاعات تماس را تأیید می‌کنند و نه مجوز ارسال پیام یا ادغام پرونده‌ها را می‌دهند.
