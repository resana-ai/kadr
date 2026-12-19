import { formatDate, formatDateTime, formatNumber, formatToman, relativeTime } from "@resana/ui/jalali";
import type { Locale, Salary } from "./types";

export { formatDate, formatDateTime, formatNumber, relativeTime };

export function salaryText(salary: Salary | null, locale: Locale, perMonth: string): string | null {
  if (!salary) return null;
  const min = salary.min?.amount;
  const max = salary.max?.amount;
  if (!min && !max) return null;
  const range =
    min && max
      ? `${formatToman(min, locale)} – ${formatToman(max, locale)}`
      : formatToman((min ?? max) as number, locale);
  return salary.period === "monthly" || !salary.period ? `${range} ${perMonth}` : range;
}

export function isRtl(locale: Locale): boolean {
  return locale === "fa";
}

export function paragraphs(text: string | null | undefined): string[] {
  return (text ?? "")
    .split(/\n{2,}/)
    .map((block) => block.trim())
    .filter(Boolean);
}
