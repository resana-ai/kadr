import { best, cityNames, fold, normalize, toPersianDigits } from "../shared/text";
import type { Adapters, FillReport, JobPayload } from "../shared/types";
import type { Control, ControlKind } from "./fields";
import { describe, discover, isEmpty, visible } from "./fields";
import { pause, peek, plain, setChoice, setCombobox, setRich, setSelect, setTags, setText } from "./fill";

export interface JobForm {
  root: HTMLElement;
  controls: Control[];
  assigned: Map<string, Control>;
  score: number;
}

const MATCH = 0.6;
const LONG: ControlKind[] = ["textarea", "rich"];
const SHORT: ControlKind[] = ["text", "number", "url", "combobox", "select"];
const CHOSEN: ControlKind[] = ["select", "radio", "checkbox", "combobox"];
const SUITS: Record<string, ControlKind[]> = {
  title: ["text"],
  description: LONG,
  requirements: LONG,
  city: [...SHORT, "radio"],
  employment_type: CHOSEN,
  remote_type: CHOSEN,
  category: CHOSEN,
  seniority: CHOSEN,
  salary_min: ["text", "number"],
  salary_max: ["text", "number"],
  apply_url: ["text", "url"],
  skills: ["text", "combobox", "textarea"],
  headcount: ["text", "number", "select"],
};
const ORDER = [
  "title",
  "description",
  "requirements",
  "apply_url",
  "salary_min",
  "salary_max",
  "employment_type",
  "remote_type",
  "city",
  "category",
  "seniority",
  "skills",
  "headcount",
];
const SENIORITY: Record<string, string[]> = {
  intern: ["کارآموز", "intern", "internship", "بدون سابقه"],
  junior: ["تازه کار", "جونیور", "کارشناس", "junior", "entry", "کمتر از سه سال", "کمتر از 3 سال", "زیر سه سال", "less than 3 years"],
  mid: ["میان رده", "مید", "کارشناس ارشد", "mid", "mid level", "associate", "سه تا شش سال", "3 تا 6 سال", "3 to 6 years"],
  senior: ["ارشد", "سنیور", "senior", "بیش از شش سال", "بیشتر از 6 سال", "more than 6 years"],
  lead: ["سرپرست", "راهبر", "lead", "team lead", "بیش از شش سال", "more than 6 years"],
  manager: ["مدیر", "manager", "بیش از شش سال", "more than 6 years"],
};

function score(control: Control, phrases: readonly string[]): number {
  let top = 0;
  for (const label of control.labels) top = Math.max(top, best(label.text, phrases) * label.weight);
  return top;
}

export function assign(controls: Control[], adapters: Adapters): Map<string, Control> {
  const pairs: { field: string; control: Control; value: number }[] = [];
  for (const field of ORDER) {
    const phrases = adapters.fields[field] ?? [];
    const kinds = SUITS[field] ?? SHORT;
    for (const control of controls) {
      if (!kinds.includes(control.kind)) continue;
      const value = score(control, phrases);
      if (value >= MATCH) pairs.push({ field, control, value });
    }
  }
  pairs.sort((a, b) => b.value - a.value || ORDER.indexOf(a.field) - ORDER.indexOf(b.field));
  const assigned = new Map<string, Control>();
  const used = new Set<Control>();
  for (const pair of pairs) {
    if (assigned.has(pair.field) || used.has(pair.control)) continue;
    assigned.set(pair.field, pair.control);
    used.add(pair.control);
  }
  if (!assigned.has("description")) {
    const long = controls.filter((control) => LONG.includes(control.kind) && !used.has(control));
    if (long.length === 1 && long[0] && assigned.has("title")) assigned.set("description", long[0]);
  }
  return assigned;
}

function container(doc: Document, controls: Control[]): HTMLElement {
  const first = controls[0]?.el;
  if (!first) return doc.body;
  const form = first.closest("form");
  if (form && controls.every((control) => form.contains(control.el))) return form;
  let node: HTMLElement | null = first.parentElement;
  while (node && !controls.every((control) => node?.contains(control.el))) node = node.parentElement;
  return node ?? doc.body;
}

export function findJobForm(doc: Document, adapters: Adapters): JobForm | null {
  const scopes: ParentNode[] = [...doc.querySelectorAll("form")].filter((form) => visible(form));
  scopes.push(doc);
  let found: JobForm | null = null;
  for (const scope of scopes) {
    const controls = discover(scope);
    if (controls.length < 2) continue;
    const assigned = assign(controls, adapters);
    if (!assigned.has("title") || !assigned.has("description")) continue;
    const extra = [...assigned.keys()].filter((field) => field !== "title" && field !== "description").length;
    const value = 2 + extra;
    if (!found || value > found.score) {
      found = { root: container(doc, [...assigned.values()]), controls, assigned, score: value };
    }
    if (scope !== doc && found.score >= 3) break;
  }
  return found;
}

function money(amount: number, control: Control): string {
  const label = normalize(control.labels.map((item) => item.text).join(" "));
  const toman = /تومان|toman/.test(label) && !/ریال|rial/.test(label);
  const million = /میلیون|million/.test(label);
  let value = toman || million ? amount / 10 : amount;
  if (million) value /= 1_000_000;
  return String(Math.round(value * 100) / 100);
}

function choicePhrases(field: string, value: string, adapters: Adapters): string[] {
  const known = adapters.choices[field]?.[value] ?? (field === "seniority" ? SENIORITY[normalize(value)] : undefined);
  return [...(known ?? []), value, value.replace(/_/g, " ")];
}

async function choose(control: Control, phrases: string[], typed?: string): Promise<string | null> {
  if (control.kind === "select") return setSelect(control, phrases);
  if (control.kind === "radio" || control.kind === "checkbox") return setChoice(control, phrases);
  if (control.kind === "combobox") return setCombobox(control, phrases, typed);
  if (control.el instanceof HTMLInputElement && typed) return setText(control.el, typed) ? typed : null;
  return null;
}

function write(control: Control, text: string): boolean {
  if (control.kind === "rich") return setRich(control.el, text);
  if (control.el instanceof HTMLInputElement || control.el instanceof HTMLTextAreaElement) {
    return setText(control.el, control.kind === "textarea" ? plain(text) : text);
  }
  return false;
}

export type Classifier = (field: string, options: string[], job: JobPayload) => Promise<string | null>;

export async function fillJob(form: JobForm, job: JobPayload, adapters: Adapters, classify?: Classifier): Promise<FillReport> {
  const report: FillReport = { filled: [], skipped: [], requiredEmpty: [], confident: false };
  const done = (field: string, control: Control, how: string) => report.filled.push({ field, label: describe(control), how });
  const skip = (field: string, reason: string) => report.skipped.push({ field, reason });
  const assigned = form.assigned;

  const title = assigned.get("title");
  if (title && write(title, job.title)) done("title", title, "text");

  const requirements = (job.requirements ?? []).filter(Boolean);
  const separate = assigned.get("requirements");
  const body =
    requirements.length && !separate
      ? `${job.description}\n\n${requirements.map((item) => `- ${item}`).join("\n")}`
      : job.description;
  const description = assigned.get("description");
  if (description && write(description, body)) done("description", description, description.kind);
  if (separate && requirements.length && write(separate, requirements.map((item) => `- ${item}`).join("\n"))) {
    done("requirements", separate, separate.kind);
  }

  const applyUrl = assigned.get("apply_url");
  if (applyUrl && job.apply_url && write(applyUrl, job.apply_url)) done("apply_url", applyUrl, "text");
  else if (job.apply_url && !applyUrl) skip("apply_url", "no_control");

  const salary = job.salary;
  for (const [field, amount] of [
    ["salary_min", salary?.min],
    ["salary_max", salary?.max],
  ] as const) {
    const control = assigned.get(field);
    if (control && amount && write(control, money(amount, control))) done(field, control, "number");
  }

  for (const field of ["employment_type", "remote_type", "seniority"] as const) {
    const control = assigned.get(field);
    const value = job[field];
    if (!control || !value) continue;
    const label = await choose(control, choicePhrases(field, value, adapters));
    if (label) done(field, control, `chose ${label}`);
    else skip(field, "no_matching_option");
  }

  const city = assigned.get("city");
  if (city && job.city) {
    const names = cityNames(job.city);
    const typed = names.find((name) => /[؀-ۿ]/.test(name)) ?? job.city;
    const label = await choose(city, names, typed);
    if (label) done("city", city, `chose ${label}`);
    else skip("city", "no_matching_option");
  }

  const category = assigned.get("category");
  if (category) {
    let label = job.category ? await choose(category, [job.category]) : null;
    if (!label && classify) {
      const labels = category.kind === "combobox" ? await peek(category) : category.choices.map((choice) => choice.label);
      const wanted = labels.length >= 2 ? await classify("category", labels, job) : null;
      if (wanted) label = await choose(category, [wanted]);
    }
    if (label) done("category", category, `chose ${label}`);
    else skip("category", "no_matching_option");
  }

  const skills = assigned.get("skills");
  if (skills && job.skills?.length) {
    const el = skills.el;
    if (el instanceof HTMLInputElement) {
      const added = await setTags(el, job.skills.slice(0, 10));
      if (added > 0) done("skills", skills, `${added} tags`);
      else if (setText(el, job.skills.join("، "))) done("skills", skills, "text");
    } else if (write(skills, job.skills.join("، "))) done("skills", skills, "text");
  }

  const headcount = assigned.get("headcount");
  if (headcount && job.headcount) {
    const count = String(job.headcount);
    const ok =
      headcount.kind === "select" ? setSelect(headcount, [count, toPersianDigits(count)]) !== null : write(headcount, count);
    if (ok) done("headcount", headcount, "number");
  }

  await pause(30);
  const fresh = discover(form.root);
  report.requiredEmpty = fresh.filter((control) => control.required && isEmpty(control)).map(describe);
  const has = (field: string) => report.filled.some((item) => item.field === field);
  report.confident = has("title") && has("description") && report.requiredEmpty.length === 0;
  return report;
}

function buttonText(el: HTMLElement): string {
  return (el instanceof HTMLInputElement ? el.value : el.textContent) ?? "";
}

export function findButton(root: ParentNode, phrases: readonly string[]): HTMLElement | null {
  let top: HTMLElement | null = null;
  let score = 0;
  for (const el of root.querySelectorAll<HTMLElement>("button,input[type='submit'],input[type='button'],[role='button'],a.btn,a.button")) {
    if (!visible(el) || (el as HTMLButtonElement).disabled || el.getAttribute("aria-disabled") === "true") continue;
    const text = `${buttonText(el)} ${el.getAttribute("aria-label") ?? ""}`;
    let value = best(text, phrases);
    if (value < 0.75) continue;
    if (el.getAttribute("type") === "submit") value += 0.1;
    if (value > score) {
      top = el;
      score = value;
    }
  }
  return top;
}

export function findSubmit(form: JobForm, adapters: Adapters): HTMLElement | null {
  return (
    findButton(form.root, adapters.submit) ??
    form.root.querySelector<HTMLElement>("button[type='submit'],input[type='submit']") ??
    findButton(form.root.ownerDocument, adapters.submit)
  );
}

export function needsSignIn(doc: Document, adapters: Adapters): boolean {
  const password = [...doc.querySelectorAll<HTMLElement>("input[type='password']")].some((el) => visible(el));
  if (password) return true;
  const fields = discover(doc).length;
  return fields <= 2 && findButton(doc, adapters.sign_in) !== null && /login|signin|sign-in|auth|ورود/.test(doc.location?.href ?? "");
}

export function hasCaptcha(root: ParentNode): boolean {
  return [...root.querySelectorAll<HTMLElement>("iframe[src*='captcha'],.g-recaptcha,.h-captcha,[data-sitekey],input[name*='captcha' i]")].some(
    (el) => visible(el),
  );
}

const SUCCESS = ["با موفقیت", "ثبت شد", "منتشر شد", "در انتظار تایید", "در انتظار بررسی", "successfully", "has been published", "job posted", "submitted for review"];
const FAILURE = ["خطا", "ناموفق", "الزامی است", "را وارد کنید", "error", "failed", "is required", "invalid"];

export function readOutcome(doc: Document, before: { url: string }): { state: "published" | "rejected" | "unknown"; url: string; message: string } {
  const url = doc.location?.href ?? "";
  const text = fold((doc.body?.innerText ?? doc.body?.textContent ?? "").slice(0, 20_000));
  const notice = [...doc.querySelectorAll<HTMLElement>("[role='alert'],[role='status'],.alert,.toast,.notification,.message,.flash")]
    .filter((el) => visible(el))
    .map((el) => (el.textContent ?? "").replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .join(" · ");
  const said = (phrases: string[], where: string) => phrases.some((phrase) => where.includes(fold(phrase)));
  const canonical = doc.querySelector<HTMLLinkElement>("link[rel='canonical']")?.href;
  const moved = url.split("#")[0] !== before.url.split("#")[0];
  if (said(SUCCESS, notice ? fold(notice) : text) && !(notice && said(FAILURE, fold(notice)))) {
    return { state: "published", url: moved ? canonical || url : url, message: notice };
  }
  if (notice && said(FAILURE, fold(notice))) return { state: "rejected", url, message: notice };
  if (moved && !doc.querySelector("input[type='password']")) {
    const stillForm = [...doc.querySelectorAll("form")].some((form) => visible(form) && form.querySelectorAll("textarea,[contenteditable]").length > 0);
    if (!stillForm) return { state: "published", url: canonical || url, message: notice };
  }
  return { state: "unknown", url, message: notice };
}
