import type { Locale, Localized } from "./types";

export function pick(value: Localized, locale: Locale): string {
  if (value == null) return "";
  if (typeof value === "string") return value;
  return (locale === "en" ? value.en || value.fa : value.fa || value.en) ?? "";
}

export function pickList(values: Localized[] | undefined, locale: Locale): string[] {
  return (values ?? []).map((value) => pick(value, locale)).filter(Boolean);
}

export function orgName(org: { name: string; name_en: string | null }, locale: Locale): string {
  return locale === "en" ? org.name_en || org.name : org.name;
}

export function jobTitle(job: { title: string; title_en: string | null }, locale: Locale): string {
  return locale === "en" ? job.title_en || job.title : job.title;
}

export function localePrefix(locale: Locale): string {
  return locale === "fa" ? "/fa" : "";
}

export function safeAccent(value: string | null | undefined): string | null {
  return value && /^#[0-9a-fA-F]{6}$/.test(value) ? value : null;
}

export function accentInk(accent: string): string {
  const channel = (offset: number) => {
    const n = Number.parseInt(accent.slice(offset, offset + 2), 16) / 255;
    return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
  };
  const luminance = 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
  return luminance >= 0.179 ? "#000" : "#fff";
}

export function careerFilters(pathname: string, search: Pick<URLSearchParams, "getAll">): Record<string, string> {
  const index = /^\/c\/[^/]+\/?$/.test(pathname);
  const posting = /^\/c\/[^/]+\/jobs\/[^/]+(?:\/apply)?\/?$/.test(pathname);
  const query: Record<string, string> = {};
  for (const key of index ? ["city", "department", "employment_type"] : posting ? ["t", "ref"] : []) {
    const [value, ...extra] = search.getAll(key);
    if (!extra.length && value && (index ? /^[^\p{Cc}]{1,120}$/u : /^[\w-]{3,40}$/).test(value)) query[key] = value;
  }
  return query;
}
