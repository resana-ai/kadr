import { useTranslations } from "next-intl";
import type { FieldSource } from "@/lib/types";

function roleText(value: unknown) {
  if (typeof value !== "string" || value.length > 120 || !/\p{L}/u.test(value)) return null;
  if (/[^\p{L}\p{M}\p{N} \u200c.,،()&+\-/#]/u.test(value) || /\p{N}{5}/u.test(value)) return null;
  return value.trim();
}

function year(value: unknown) {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const text = String(value).replace(/[۰-۹٠-٩]/g, (digit) => String(digit.charCodeAt(0) & 15));
  return /^(13|14|19|20)\d{2}$/.test(text) ? Number(text) : null;
}

function readJob(item: unknown) {
  if (!item || typeof item !== "object" || Array.isArray(item)) return null;
  const row = item as Record<string, unknown>;
  const title = roleText(row.title);
  const company = roleText(row.company);
  const start = year(row.from);
  const current = typeof row.to === "string" && /^(?:present|اکنون|کنون)$/i.test(row.to);
  const end = current ? null : year(row.to);
  if (!title || !company || !start || (!current && !end)) return null;
  if (end && (end < start || end - start > 75)) return null;
  return { title, company, start, end };
}

export function WorkHistory({ entries, source, hasApplication }: {
  entries: unknown;
  source?: FieldSource;
  hasApplication: boolean;
}) {
  const t = useTranslations("candidates");
  if (!Array.isArray(entries) || !entries.length) return null;
  const rows = entries.slice(0, 12).map(readJob).filter((item) => item !== null);
  const unverified = source?.source !== "manual" || source.low_confidence;
  return (
    <section aria-label={t("history.title")} className="min-w-0 space-y-3">
      <h3 className="font-semibold">{t("history.title")}</h3>
      {unverified && rows.length > 0 ? (
        <p className="rounded-control border border-line bg-surface-2 p-3 text-sm leading-6">{t("history.verify")}</p>
      ) : null}
      {rows.length ? (
        <ol className="divide-y divide-line">
          {rows.map((row, index) => (
            <li key={index} className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-3">
              <div className="min-w-0 flex-1 basis-44 [overflow-wrap:anywhere]">
                <bdi className="block font-medium">{row.title}</bdi>
                <bdi className="block text-sm text-muted">{row.company}</bdi>
              </div>
              <div className="text-sm text-muted tabular-nums">
                {t("history.period", { start: String(row.start), end: row.end ? String(row.end) : t("history.current") })}
              </div>
            </li>
          ))}
        </ol>
      ) : null}
      {rows.length !== entries.length ? <p className="text-sm text-muted">{t("history.partial")}</p> : null}
      {hasApplication ? (
        <a href="#applications" className="inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4">
          {t("review.original")}
        </a>
      ) : null}
    </section>
  );
}
