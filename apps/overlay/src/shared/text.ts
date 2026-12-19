const LETTERS: Record<string, string> = {
  "ي": "ی",
  "ى": "ی",
  "ئ": "ی",
  "ك": "ک",
  "ة": "ه",
  "ۀ": "ه",
  "أ": "ا",
  "إ": "ا",
  "آ": "ا",
  "ؤ": "و",
};
const NOISE = /[\u200b-\u200f\u202a-\u202e\u2066-\u2069\u0640\u064b-\u065f\u0670\ufeff]/g;
const PUNCTUATION = /[*:\uff1a\u061b\u060c,;!?\u061f()[\]{}<>\u00ab\u00bb"'`|/\\\u2026._-]+/g;
const REQUIRED_WORDS = /(اجباری|الزامی|ضروری|required|optional|اختیاری)/g;

export function toAsciiDigits(input: string): string {
  return input.replace(/[۰-۹٠-٩]/g, (digit) => {
    const code = digit.charCodeAt(0);
    return String(code >= 0x06f0 ? code - 0x06f0 : code - 0x0660);
  });
}

export function toPersianDigits(input: string): string {
  return input.replace(/[0-9]/g, (digit) => String.fromCharCode(0x06f0 + Number(digit)));
}

export function fold(input: string | null | undefined): string {
  if (!input) return "";
  let text = input.normalize("NFKC").replace(NOISE, " ");
  text = text.replace(/[\u064a\u0649\u0626\u0643\u0629\u06c0\u0623\u0625\u0622\u0624]/g, (char) => LETTERS[char] ?? char);
  return toAsciiDigits(text).toLowerCase().replace(PUNCTUATION, " ").replace(/\s+/g, " ").trim();
}

export function normalize(input: string | null | undefined): string {
  return fold(input).replace(REQUIRED_WORDS, " ").replace(/\s+/g, " ").trim();
}

export function words(input: string): string[] {
  const text = normalize(input);
  return text ? text.split(" ") : [];
}

export function similarity(label: string, phrase: string): number {
  const a = normalize(label);
  const b = normalize(phrase);
  if (!a || !b) return 0;
  if (a === b) return 1;
  const left = a.split(" ");
  const right = b.split(" ");
  const shared = right.filter((word) => left.includes(word)).length;
  if (shared === right.length) {
    return Math.max(0.55, 0.96 - 0.07 * (left.length - right.length));
  }
  if (a.includes(b)) return 0.8;
  if (shared === 0) return 0;
  const overlap = shared / Math.max(left.length, right.length);
  return overlap >= 0.5 ? 0.35 + overlap * 0.3 : 0;
}

export function best(label: string, phrases: readonly string[]): number {
  let top = 0;
  for (const phrase of phrases) top = Math.max(top, similarity(label, phrase));
  return top;
}

const CITIES: [string, string][] = [
  ["tehran", "تهران"],
  ["isfahan", "اصفهان"],
  ["esfahan", "اصفهان"],
  ["mashhad", "مشهد"],
  ["shiraz", "شیراز"],
  ["tabriz", "تبریز"],
  ["karaj", "کرج"],
  ["qom", "قم"],
  ["ahvaz", "اهواز"],
  ["kermanshah", "کرمانشاه"],
  ["rasht", "رشت"],
  ["yazd", "یزد"],
  ["urmia", "ارومیه"],
  ["kerman", "کرمان"],
  ["arak", "اراک"],
  ["hamedan", "همدان"],
  ["bandar abbas", "بندرعباس"],
  ["qazvin", "قزوین"],
  ["zanjan", "زنجان"],
  ["sari", "ساری"],
  ["gorgan", "گرگان"],
  ["kish", "کیش"],
  ["ardabil", "اردبیل"],
  ["sanandaj", "سنندج"],
  ["bushehr", "بوشهر"],
  ["zahedan", "زاهدان"],
  ["birjand", "بیرجند"],
  ["semnan", "سمنان"],
  ["ilam", "ایلام"],
  ["khorramabad", "خرم اباد"],
  ["shahrekord", "شهرکرد"],
  ["yasuj", "یاسوج"],
  ["bojnord", "بجنورد"],
];

export function cityNames(city: string): string[] {
  const wanted = normalize(city);
  if (!wanted) return [];
  const names = new Set([wanted]);
  for (const [latin, persian] of CITIES) {
    const local = normalize(persian);
    if (wanted === latin || wanted === local) {
      names.add(latin);
      names.add(local);
    }
  }
  return [...names];
}

export function looksLikeName(text: string): boolean {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (cleaned.length < 3 || cleaned.length > 60) return false;
  if (/[0-9۰-۹@:/\\|]/.test(cleaned)) return false;
  const parts = cleaned.split(" ");
  if (parts.length < 2 || parts.length > 5) return false;
  return parts.every((part) => /^[\p{L}\u200c.'-]+$/u.test(part));
}

const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+/g;
const PHONE = /(?<![0-9])(?:\+98|0098|0)?9(?:[ \u200c-]?[0-9]){9}(?![0-9])/g;

export function emailsIn(text: string): string[] {
  return [...new Set((text.match(EMAIL) ?? []).map((email) => email.toLowerCase()))];
}

export function phonesIn(text: string): string[] {
  const found = toAsciiDigits(text).match(PHONE) ?? [];
  return [...new Set(found.map((phone) => `0${phone.replace(/[ \u200c-]/g, "").replace(/^(\+98|0098|0)/, "")}`))];
}

export function clip(text: string, limit: number): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  return cleaned.length > limit ? `${cleaned.slice(0, limit - 1).trimEnd()}…` : cleaned;
}
