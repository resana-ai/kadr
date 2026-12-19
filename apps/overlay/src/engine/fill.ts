import { best, normalize } from "../shared/text";
import type { Choice, Control } from "./fields";
import { visible } from "./fields";

export const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

function nativeSet(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, value: string): void {
  const proto =
    el instanceof HTMLTextAreaElement
      ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement
        ? HTMLSelectElement.prototype
        : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
  if (setter) setter.call(el, value);
  else el.value = value;
}

function fire(el: Element, type: string, init: EventInit = {}): void {
  const Ctor = type === "input" && typeof InputEvent === "function" ? InputEvent : Event;
  el.dispatchEvent(new Ctor(type, { bubbles: true, cancelable: true, ...init }));
}

export function setText(el: HTMLInputElement | HTMLTextAreaElement, value: string): boolean {
  const limit = el.maxLength > 0 ? el.maxLength : 0;
  const text = limit && value.length > limit ? `${value.slice(0, limit - 1).trimEnd()}…` : value;
  el.focus();
  nativeSet(el, text);
  fire(el, "input");
  fire(el, "change");
  fire(el, "blur");
  return el.value === text;
}

function html(text: string): string {
  const escape = (line: string) => line.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const blocks: string[] = [];
  let items: string[] = [];
  let lines: string[] = [];
  const flush = () => {
    if (lines.length) blocks.push(`<p>${lines.join("<br>")}</p>`);
    if (items.length) blocks.push(`<ul>${items.map((item) => `<li>${item}</li>`).join("")}</ul>`);
    lines = [];
    items = [];
  };
  for (const raw of text.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trim();
    const heading = /^#{1,6}\s+(.*)$/.exec(line);
    const bullet = /^(?:[-*•–]|\d{1,2}[.)])\s+(.*)$/.exec(line);
    const inline = (value: string) => escape(value).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    if (!line) flush();
    else if (heading) {
      flush();
      blocks.push(`<p><strong>${inline(heading[1] ?? "")}</strong></p>`);
    } else if (bullet) {
      if (lines.length) {
        blocks.push(`<p>${lines.join("<br>")}</p>`);
        lines = [];
      }
      items.push(inline(bullet[1] ?? ""));
    } else {
      if (items.length) {
        blocks.push(`<ul>${items.map((item) => `<li>${item}</li>`).join("")}</ul>`);
        items = [];
      }
      lines.push(inline(line));
    }
  }
  flush();
  return blocks.join("");
}

export function plain(text: string): string {
  return text
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((raw) => {
      const line = raw.trim();
      const heading = /^#{1,6}\s+(.*)$/.exec(line);
      const bullet = /^(?:[-*•–]|\d{1,2}[.)])\s+(.*)$/.exec(line);
      const value = heading ? (heading[1] ?? "") : bullet ? `• ${bullet[1] ?? ""}` : line;
      return value.replace(/\*\*(.+?)\*\*/g, "$1").replace(/`([^`]+)`/g, "$1");
    })
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export function setRich(el: HTMLElement, text: string): boolean {
  const doc = el.ownerDocument;
  const squash = (value: string) => normalize(value).replace(/[\s•]+/g, "");
  const wanted = squash(plain(text)).slice(0, 32);
  const landed = () => squash(el.textContent ?? "").includes(wanted);
  el.focus();
  const selection = doc.getSelection();
  if (selection) {
    const range = doc.createRange();
    range.selectNodeContents(el);
    selection.removeAllRanges();
    selection.addRange(range);
  }
  const markup = html(text);
  if (typeof DataTransfer === "function" && typeof ClipboardEvent === "function") {
    const data = new DataTransfer();
    data.setData("text/html", markup);
    data.setData("text/plain", plain(text));
    el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
    if (landed()) return true;
  }
  if (typeof doc.execCommand === "function") {
    try {
      doc.execCommand("selectAll", false);
      if (doc.execCommand("insertHTML", false, markup) && landed()) return true;
    } catch {
      el.textContent = "";
    }
  }
  if (el.getAttribute("contenteditable") === "plaintext-only") el.textContent = plain(text);
  else el.innerHTML = markup;
  fire(el, "input", { inputType: "insertFromPaste" } as EventInit);
  fire(el, "change");
  fire(el, "blur");
  return landed();
}

export function pick(choices: Choice[], phrases: readonly string[], floor = 0.75): Choice | null {
  let top: Choice | null = null;
  let score = 0;
  for (const choice of choices) {
    const value = Math.max(best(choice.label, phrases), best(choice.value, phrases) * 0.9);
    if (value > score) {
      top = choice;
      score = value;
    }
  }
  return score >= floor ? top : null;
}

export function setSelect(control: Control, phrases: readonly string[]): string | null {
  const select = control.el as HTMLSelectElement;
  const choice = pick(control.choices, phrases);
  if (!choice) return null;
  select.focus();
  nativeSet(select, choice.value);
  fire(select, "input");
  fire(select, "change");
  fire(select, "blur");
  return select.value === choice.value ? choice.label : null;
}

export function setChoice(control: Control, phrases: readonly string[]): string | null {
  const choice = pick(control.choices, phrases);
  if (!choice) return null;
  const input = choice.el as HTMLInputElement;
  if (!input.checked) input.click();
  if (!input.checked) {
    input.checked = true;
    fire(input, "input");
    fire(input, "change");
  }
  return input.checked ? choice.label : null;
}

function press(el: Element, key: string): void {
  for (const type of ["keydown", "keyup"]) {
    el.dispatchEvent(new KeyboardEvent(type, { key, code: key, bubbles: true, cancelable: true }));
  }
}

function click(el: HTMLElement): void {
  for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup"]) {
    const Ctor = type.startsWith("pointer") && typeof PointerEvent === "function" ? PointerEvent : MouseEvent;
    el.dispatchEvent(new Ctor(type, { bubbles: true, cancelable: true }));
  }
  el.click();
}

function options(control: Control): Choice[] {
  const doc = control.el.ownerDocument;
  const owned = (control.el.getAttribute("aria-controls") ?? control.el.getAttribute("aria-owns") ?? "")
    .split(/\s+/)
    .filter(Boolean)
    .map((id) => doc.getElementById(id))
    .filter((el): el is HTMLElement => el !== null);
  const scopes: ParentNode[] = owned.length ? owned : [doc];
  const found: Choice[] = [];
  for (const scope of scopes) {
    for (const el of scope.querySelectorAll<HTMLElement>("[role='option'],[role='menuitemradio'],li[data-value]")) {
      if (!visible(el)) continue;
      found.push({ label: (el.textContent ?? "").replace(/\s+/g, " ").trim(), value: el.getAttribute("data-value") ?? "", el });
    }
  }
  return found;
}

export async function peek(control: Control): Promise<string[]> {
  const el = control.el;
  click(el);
  el.focus();
  let found: Choice[] = [];
  for (let attempt = 0; attempt < 12 && !found.length; attempt += 1) {
    await pause(60);
    found = options(control);
  }
  press(el, "Escape");
  if (options(control).length) click(el);
  await pause(40);
  return found.map((choice) => choice.label).filter(Boolean);
}

export async function setCombobox(control: Control, phrases: readonly string[], typed?: string): Promise<string | null> {
  const el = control.el;
  click(el);
  el.focus();
  if (typed && el instanceof HTMLInputElement) {
    nativeSet(el, typed);
    fire(el, "input");
  }
  let choice: Choice | null = null;
  for (let attempt = 0; attempt < 12 && !choice; attempt += 1) {
    await pause(60);
    choice = pick(options(control), phrases);
  }
  if (!choice) {
    press(el, "Escape");
    return null;
  }
  click(choice.el);
  await pause(40);
  return choice.label;
}

export async function setTags(el: HTMLInputElement, values: readonly string[]): Promise<number> {
  let added = 0;
  for (const value of values) {
    el.focus();
    nativeSet(el, value);
    fire(el, "input");
    press(el, "Enter");
    el.dispatchEvent(new KeyboardEvent("keypress", { key: "Enter", code: "Enter", bubbles: true, cancelable: true }));
    await pause(20);
    if (el.value === "" || el.value !== value) added += 1;
    else {
      nativeSet(el, "");
      fire(el, "input");
    }
  }
  return added;
}
