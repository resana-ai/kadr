export type Locale = "fa" | "en";

const TZ = "Asia/Tehran";

function intlLocale(locale: Locale): string {
  return locale === "fa" ? "fa-IR-u-ca-persian-nu-arabext" : "en-GB";
}

function toDate(value: string | number | Date): Date {
  return value instanceof Date ? value : new Date(value);
}

function parts(value: string | number | Date, locale: Locale, options: Intl.DateTimeFormatOptions): Record<string, string> {
  return new Intl.DateTimeFormat(intlLocale(locale), { timeZone: TZ, ...options })
    .formatToParts(toDate(value))
    .reduce<Record<string, string>>((acc, part) => {
      if (part.type !== "literal") acc[part.type] = part.value;
      return acc;
    }, {});
}

export function formatDate(
  value: string | number | Date,
  locale: Locale = "en",
  options: { weekday?: "long" | "short"; year?: boolean } = {},
): string {
  const p = parts(value, locale, {
    year: "numeric",
    month: "long",
    day: "numeric",
    ...(options.weekday ? { weekday: options.weekday } : {}),
  });
  const year = options.year === false ? "" : ` ${p.year ?? ""}`;
  if (locale === "fa") return `${p.weekday ? `${p.weekday} ` : ""}${p.day} ${p.month}${year}`;
  return `${p.weekday ? `${p.weekday}, ` : ""}${p.day} ${p.month}${year}`;
}

export function formatTime(value: string | number | Date, locale: Locale = "en"): string {
  const p = parts(value, locale, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  return `${p.hour}:${p.minute}`;
}

export function formatDateTime(value: string | number | Date, locale: Locale = "en"): string {
  const date = formatDate(value, locale, { weekday: "long" });
  return locale === "fa" ? `${date}، ساعت ${formatTime(value, locale)}` : `${date} at ${formatTime(value, locale)}`;
}

export function formatShortDate(value: string | number | Date, locale: Locale = "en"): string {
  return formatDate(value, locale, { year: false });
}

export function formatNumber(value: number, locale: Locale = "en", options: Intl.NumberFormatOptions = {}): string {
  return new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US", options).format(value);
}

export function formatToman(rial: number, locale: Locale = "en"): string {
  const toman = Math.round(rial / 10);
  if (toman >= 1_000_000) {
    const millions = toman / 1_000_000;
    return locale === "fa"
      ? `${formatNumber(millions, locale, { maximumFractionDigits: 1 })} میلیون تومان`
      : `${formatNumber(millions, locale, { maximumFractionDigits: 1 })}M toman`;
  }
  return locale === "fa" ? `${formatNumber(toman, locale)} تومان` : `${formatNumber(toman, locale)} toman`;
}

export function relativeTime(value: string | number | Date, locale: Locale = "en", now: Date = new Date()): string {
  const diff = (toDate(value).getTime() - now.getTime()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(locale === "fa" ? "fa-IR" : "en", { numeric: "auto" });
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ["year", 31_536_000],
    ["month", 2_592_000],
    ["week", 604_800],
    ["day", 86_400],
    ["hour", 3_600],
    ["minute", 60],
  ];
  for (const [unit, seconds] of steps) {
    if (Math.abs(diff) >= seconds) return rtf.format(Math.round(diff / seconds), unit);
  }
  return rtf.format(Math.round(diff), "second");
}

const BREAKS = [
  -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178,
];

function div(a: number, b: number): number {
  return Math.trunc(a / b);
}

function mod(a: number, b: number): number {
  return a - Math.trunc(a / b) * b;
}

function jalCal(jy: number): { leap: number; gy: number; march: number } {
  const gy = jy + 621;
  let leapJ = -14;
  let jp = BREAKS[0] ?? -61;
  let jump = 0;
  let index = 1;
  for (; index < BREAKS.length; index += 1) {
    const jm = BREAKS[index] ?? 0;
    jump = jm - jp;
    if (jy < jm) break;
    leapJ = leapJ + div(jump, 33) * 8 + div(mod(jump, 33), 4);
    jp = jm;
  }
  let n = jy - jp;
  leapJ = leapJ + div(n, 33) * 8 + div(mod(n, 33) + 3, 4);
  if (mod(jump, 33) === 4 && jump - n === 4) leapJ += 1;
  const leapG = div(gy, 4) - div((div(gy, 100) + 1) * 3, 4) - 150;
  const march = 20 + leapJ - leapG;
  if (jump - n < 6) n = n - jump + div(jump + 4, 33) * 33;
  let leap = mod(mod(n + 1, 33) - 1, 4);
  if (leap === -1) leap = 4;
  return { leap, gy, march };
}

function g2d(gy: number, gm: number, gd: number): number {
  let d = div((gy + div(gm - 8, 6) + 100100) * 1461, 4) + div(153 * mod(gm + 9, 12) + 2, 5) + gd - 34840408;
  d = d - div(div(gy + 100100 + div(gm - 8, 6), 100) * 3, 4) + 752;
  return d;
}

function d2g(jdn: number): { gy: number; gm: number; gd: number } {
  let j = 4 * jdn + 139361631;
  j = j + div(div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908;
  const i = div(mod(j, 1461), 4) * 5 + 308;
  const gd = div(mod(i, 153), 5) + 1;
  const gm = mod(div(i, 153), 12) + 1;
  const gy = div(j, 1461) - 100100 + div(8 - gm, 6);
  return { gy, gm, gd };
}

export interface JalaliDate {
  jy: number;
  jm: number;
  jd: number;
}

export function toJalali(date: Date): JalaliDate {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: TZ, year: "numeric", month: "numeric", day: "numeric" })
    .formatToParts(date)
    .reduce<Record<string, number>>((acc, part) => {
      if (part.type !== "literal") acc[part.type] = Number(part.value);
      return acc;
    }, {});
  const jdn = g2d(parts.year ?? 2000, parts.month ?? 1, parts.day ?? 1);
  let jy = (parts.year ?? 2000) - 621;
  const r = jalCal(jy);
  const jdn1f = g2d(r.gy, 3, r.march);
  let k = jdn - jdn1f;
  if (k >= 0) {
    if (k <= 185) return { jy, jm: 1 + div(k, 31), jd: mod(k, 31) + 1 };
    k -= 186;
  } else {
    jy -= 1;
    k += 179;
    if (r.leap === 1) k += 1;
  }
  return { jy, jm: 7 + div(k, 30), jd: mod(k, 30) + 1 };
}

export function jalaliToGregorian(jy: number, jm: number, jd: number): { gy: number; gm: number; gd: number } {
  const r = jalCal(jy);
  const jdn = g2d(r.gy, 3, r.march) + (jm - 1) * 31 - div(jm, 7) * (jm - 7) + jd - 1;
  return d2g(jdn);
}

export function jalaliMonthLength(jy: number, jm: number): number {
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  return jalCal(jy).leap === 0 ? 30 : 29;
}

export const JALALI_MONTHS = [
  "فروردین",
  "اردیبهشت",
  "خرداد",
  "تیر",
  "مرداد",
  "شهریور",
  "مهر",
  "آبان",
  "آذر",
  "دی",
  "بهمن",
  "اسفند",
];

export const WEEKDAYS_FA = ["ش", "ی", "د", "س", "چ", "پ", "ج"];
