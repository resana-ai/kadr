import { best } from "../shared/text";
import type { FilledField } from "../shared/types";
import type { Control } from "./fields";
import { describe, discover } from "./fields";
import { setSelect, setText } from "./fill";

export const PERSON_FIELDS: Record<string, string[]> = {
  first_name: ["نام", "نام کوچک", "first name", "given name"],
  last_name: ["نام خانوادگی", "فامیلی", "last name", "family name", "surname"],
  full_name: ["نام و نام خانوادگی", "نام کامل", "full name", "name"],
  father_name: ["نام پدر", "father name"],
  national_id: ["کد ملی", "شماره ملی", "کدملی", "national id", "national code"],
  birth_date: ["تاریخ تولد", "birth date", "date of birth"],
  mobile: ["شماره موبایل", "تلفن همراه", "موبایل", "شماره همراه", "mobile", "cell phone", "phone"],
  email: ["ایمیل", "پست الکترونیک", "رایانامه", "email", "e-mail"],
  address: ["آدرس", "نشانی", "محل سکونت", "address"],
  postal_code: ["کد پستی", "postal code", "zip code"],
  iban: ["شماره شبا", "شبا", "iban", "sheba"],
  start_date: ["تاریخ شروع به کار", "تاریخ شروع", "start date"],
  role: ["عنوان شغلی", "سمت", "job title", "position", "role"],
};
const ORDER = ["full_name", "last_name", "first_name", "father_name", "national_id", "birth_date", "mobile", "email", "postal_code", "iban", "address", "start_date", "role"];
const MATCH = 0.72;

export function assignPerson(controls: Control[]): Map<string, Control> {
  const pairs: { field: string; control: Control; value: number }[] = [];
  for (const field of ORDER) {
    for (const control of controls) {
      if (!["text", "number", "textarea", "select"].includes(control.kind)) continue;
      let value = 0;
      for (const label of control.labels) value = Math.max(value, best(label.text, PERSON_FIELDS[field] ?? []) * label.weight);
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
  return assigned;
}

export function looksLikePersonForm(doc: Document): boolean {
  const assigned = assignPerson(discover(doc));
  const identity = ["national_id", "birth_date", "iban", "father_name", "postal_code"].filter((field) => assigned.has(field)).length;
  const named = assigned.has("full_name") || (assigned.has("first_name") && assigned.has("last_name"));
  return named && identity >= 1;
}

export function fillPerson(doc: Document, person: Record<string, string | null | undefined>): FilledField[] {
  const assigned = assignPerson(discover(doc));
  const values: Record<string, string | null | undefined> = { ...person };
  if (!values.full_name && values.first_name && values.last_name) values.full_name = `${values.first_name} ${values.last_name}`;
  const filled: FilledField[] = [];
  for (const [field, control] of assigned) {
    const value = values[field];
    if (!value) continue;
    const el = control.el;
    const ok =
      control.kind === "select"
        ? setSelect(control, [value]) !== null
        : (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) && setText(el, value);
    if (ok) filled.push({ field, label: describe(control), how: control.kind });
  }
  return filled;
}
