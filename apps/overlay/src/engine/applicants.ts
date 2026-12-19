import { emailsIn, looksLikeName, normalize, phonesIn } from "../shared/text";
import type { Applicant } from "../shared/types";
import { visible } from "./fields";

const RESUME_TEXT = /resume|\bcv\b|رزومه|دانلود|download/i;
const RESUME_FILE = /\.(pdf|docx?|rtf)(\?|$)|\/download(\/|\?|$)|\/cv(\.|\/|\?|$)/i;
const BLOCKS = "td,th,p,div,li,h1,h2,h3,h4,h5,h6,dd,dt";
const ROWS = ["table tbody tr", "[role='row']", "li", "article", "[class*='applicant' i]", "[class*='resume' i]", "[class*='candidate' i]", ".card"];

function text(el: Element | null | undefined): string {
  return (el?.textContent ?? "").replace(/\s+/g, " ").trim();
}

function absolute(href: string | null | undefined, base: string): string | undefined {
  if (!href || href.startsWith("javascript:") || href === "#") return undefined;
  try {
    const url = new URL(href, base);
    return /^https?:$/.test(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}

function spaced(row: Element): string {
  const copy = row.cloneNode(true) as Element;
  for (const br of copy.querySelectorAll("br")) br.replaceWith(" \n ");
  for (const block of copy.querySelectorAll(BLOCKS)) block.append(" \n ");
  return (copy.textContent ?? "").replace(/[ \t]+/g, " ").trim();
}

function resumeScore(a: HTMLAnchorElement): number {
  const href = a.getAttribute("href") ?? "";
  let value = 0;
  if (RESUME_FILE.test(href) || a.hasAttribute("download")) value += 2;
  if (RESUME_TEXT.test(text(a))) value += 2;
  if (/resume|cv/i.test(href)) value += 1;
  return value;
}

function nameIn(row: Element): string {
  const marked = [...row.querySelectorAll("[class*='name' i], [data-name], [itemprop='name'], h2, h3, h4, strong, a, td, span")];
  for (const el of marked) {
    const value = text(el);
    if (looksLikeName(value)) return value;
  }
  return "";
}

function read(row: Element, base: string): Applicant | null {
  const name = nameIn(row);
  if (!name) return null;
  const body = spaced(row);
  const links = [...row.querySelectorAll<HTMLAnchorElement>("a[href]")];
  const ranked = links.map((a) => ({ a, value: resumeScore(a) })).sort((x, y) => y.value - x.value);
  const resume = ranked[0] && ranked[0].value >= 2 ? ranked[0].a : undefined;
  const profile = links.find((a) => a !== resume && !/^(mailto|tel):/.test(a.getAttribute("href") ?? ""));
  const applicant: Applicant = {
    name,
    email: emailsIn(body)[0],
    phone: phonesIn(body)[0],
    resume_url: absolute(resume?.getAttribute("href"), base),
    profile_url: absolute(profile?.getAttribute("href"), base),
    applied_at: row.querySelector("time")?.getAttribute("datetime") ?? undefined,
    external_id: row.getAttribute("data-id") ?? row.getAttribute("data-applicant-id") ?? row.id ?? undefined,
  };
  if (!applicant.external_id) delete applicant.external_id;
  return applicant.email || applicant.phone || applicant.resume_url || applicant.profile_url ? applicant : null;
}

export function extractApplicants(doc: Document, base: string): Applicant[] {
  let found: Applicant[] = [];
  for (const selector of ROWS) {
    const rows = [...doc.querySelectorAll(selector)].filter((row) => visible(row) && !row.querySelector(selector));
    const people = rows.map((row) => read(row, base)).filter((item): item is Applicant => item !== null);
    if (people.length > found.length) found = people;
    if (found.length >= 2 && selector === "table tbody tr") break;
  }
  const seen = new Set<string>();
  return found.filter((person) => {
    const key = normalize(`${person.name}|${person.email ?? person.phone ?? person.resume_url ?? person.profile_url ?? ""}`);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function looksLikeApplicants(doc: Document, base: string): boolean {
  const heading = normalize([...doc.querySelectorAll("h1,h2,title")].map((el) => text(el)).join(" "));
  const hinted = /رزومه|متقاضی|کارجو|درخواست|applicant|candidate|application|resume/.test(heading);
  return hinted && extractApplicants(doc, base).length >= 1;
}
