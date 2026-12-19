import { normalize } from "../shared/text";

export type ControlKind = "text" | "number" | "url" | "textarea" | "rich" | "select" | "combobox" | "radio" | "checkbox";

export interface Choice {
  label: string;
  value: string;
  el: HTMLElement;
}

export interface Label {
  text: string;
  weight: number;
}

export interface Control {
  el: HTMLElement;
  kind: ControlKind;
  labels: Label[];
  required: boolean;
  choices: Choice[];
}

const RICH = [
  "[contenteditable='true']",
  "[contenteditable='']",
  "[contenteditable='plaintext-only']",
  ".ql-editor",
  ".ProseMirror",
  ".ck-editor__editable",
  ".public-DraftEditor-content",
].join(",");
const SKIPPED_INPUTS = new Set(["hidden", "submit", "button", "reset", "image", "file", "password", "search", "range", "color"]);
const NEARBY_LIMIT = 80;

function escapeId(id: string): string {
  if (typeof CSS !== "undefined" && typeof CSS.escape === "function") return CSS.escape(id);
  return id.replace(/["\\\]]/g, "\\$&");
}

export function visible(el: Element): boolean {
  let node: Element | null = el;
  while (node && node instanceof HTMLElement) {
    if (node.hidden || node.getAttribute("aria-hidden") === "true") return false;
    const style = node.ownerDocument.defaultView?.getComputedStyle(node);
    if (style && (style.display === "none" || style.visibility === "hidden")) return false;
    node = node.parentElement;
  }
  return true;
}

function textOf(el: Element | null): string {
  if (!el) return "";
  const copy = el.cloneNode(true) as Element;
  for (const inner of copy.querySelectorAll("input,select,textarea,button,script,style,[contenteditable]")) inner.remove();
  return (copy.textContent ?? "").replace(/\s+/g, " ").trim();
}

function push(labels: Label[], text: string | null | undefined, weight: number): void {
  const cleaned = (text ?? "").replace(/\s+/g, " ").trim();
  if (!cleaned || cleaned.length > NEARBY_LIMIT) return;
  if (!labels.some((label) => normalize(label.text) === normalize(cleaned))) labels.push({ text: cleaned, weight });
}

function splitName(name: string | null): string {
  return (name ?? "")
    .replace(/\[\]$/, "")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/[_\-.[\]]+/g, " ")
    .trim();
}

function precedingText(el: Element): string {
  let node: Element | null = el;
  for (let depth = 0; depth < 4 && node; depth += 1) {
    let sibling = node.previousElementSibling;
    while (sibling) {
      if (!sibling.querySelector("input,select,textarea,[contenteditable]")) {
        const text = textOf(sibling);
        if (text) return text;
      }
      sibling = sibling.previousElementSibling;
    }
    const parent: Element | null = node.parentElement;
    if (!parent || parent.tagName === "FORM" || parent.tagName === "BODY") break;
    if (parent.querySelectorAll("input:not([type=hidden]),select,textarea,[contenteditable]").length > 1) {
      const own = [...parent.childNodes]
        .filter((child) => child.nodeType === 3)
        .map((child) => child.textContent ?? "")
        .join(" ")
        .trim();
      if (own) return own;
      break;
    }
    node = parent;
  }
  return "";
}

export function labelsFor(el: HTMLElement): Label[] {
  const labels: Label[] = [];
  const doc = el.ownerDocument;
  if (el.id) {
    for (const label of doc.querySelectorAll(`label[for="${escapeId(el.id)}"]`)) push(labels, textOf(label), 1);
  }
  const wrapping = el.closest("label");
  if (wrapping) push(labels, textOf(wrapping), 1);
  for (const id of (el.getAttribute("aria-labelledby") ?? "").split(/\s+/).filter(Boolean)) {
    push(labels, textOf(doc.getElementById(id)), 1);
  }
  push(labels, el.getAttribute("aria-label"), 0.95);
  push(labels, el.getAttribute("placeholder") ?? el.getAttribute("data-placeholder"), 0.85);
  push(labels, precedingText(el), 0.8);
  push(labels, el.getAttribute("title"), 0.7);
  push(labels, splitName(el.getAttribute("name")), 0.7);
  push(labels, splitName(el.id), 0.6);
  return labels;
}

function isRequired(el: HTMLElement, labels: Label[]): boolean {
  if (el.hasAttribute("required") || el.getAttribute("aria-required") === "true") return true;
  const doc = el.ownerDocument;
  const marked = [
    ...(el.id ? [...doc.querySelectorAll(`label[for="${escapeId(el.id)}"]`)] : []),
    ...(el.closest("label") ? [el.closest("label") as Element] : []),
  ];
  if (marked.some((label) => /[*＊]/.test(label.textContent ?? ""))) return true;
  return labels.some((label) => label.weight >= 0.8 && /[*＊]|اجباری|الزامی|\brequired\b/i.test(label.text));
}

function groupLabel(first: HTMLElement): Label[] {
  const labels: Label[] = [];
  const fieldset = first.closest("fieldset");
  if (fieldset) push(labels, textOf(fieldset.querySelector("legend")), 1);
  const group = first.closest("[role='radiogroup'],[role='group']");
  if (group instanceof HTMLElement) {
    for (const id of (group.getAttribute("aria-labelledby") ?? "").split(/\s+/).filter(Boolean)) {
      push(labels, textOf(first.ownerDocument.getElementById(id)), 1);
    }
    push(labels, group.getAttribute("aria-label"), 0.95);
    push(labels, precedingText(group), 0.8);
  }
  if (!labels.length) {
    const holder = first.closest("label")?.parentElement ?? first.parentElement;
    if (holder) push(labels, precedingText(holder), 0.8);
  }
  push(labels, splitName(first.getAttribute("name")), 0.7);
  return labels;
}

function choiceLabel(input: HTMLElement): string {
  const doc = input.ownerDocument;
  const explicit = input.id ? doc.querySelector(`label[for="${escapeId(input.id)}"]`) : null;
  return textOf(explicit) || textOf(input.closest("label")) || input.getAttribute("aria-label") || input.getAttribute("value") || "";
}

export function discover(root: ParentNode): Control[] {
  const controls: Control[] = [];
  const groups = new Map<string, HTMLInputElement[]>();
  const seen = new Set<Element>();

  for (const el of root.querySelectorAll<HTMLElement>(RICH)) {
    if (!visible(el) || el.closest("[contenteditable='false']")) continue;
    if ([...seen].some((known) => known.contains(el))) continue;
    seen.add(el);
    const labels = labelsFor(el);
    controls.push({ el, kind: "rich", labels, required: isRequired(el, labels), choices: [] });
  }

  for (const el of root.querySelectorAll<HTMLElement>("input,select,textarea,[role='combobox'],button[aria-haspopup='listbox']")) {
    if ([...seen].some((known) => known.contains(el)) || !visible(el)) continue;
    if (el instanceof HTMLInputElement) {
      const type = (el.getAttribute("type") ?? "text").toLowerCase();
      if (SKIPPED_INPUTS.has(type) || el.disabled || el.readOnly) continue;
      if (type === "radio" || type === "checkbox") {
        const key = `${type}:${el.name || el.id || controls.length}`;
        const members = groups.get(key) ?? [];
        members.push(el);
        groups.set(key, members);
        continue;
      }
      if (el.getAttribute("role") === "combobox" || el.getAttribute("aria-autocomplete")) {
        const labels = labelsFor(el);
        controls.push({ el, kind: "combobox", labels, required: isRequired(el, labels), choices: [] });
        continue;
      }
      const kind: ControlKind = type === "number" ? "number" : type === "url" ? "url" : "text";
      const labels = labelsFor(el);
      controls.push({ el, kind, labels, required: isRequired(el, labels), choices: [] });
    } else if (el instanceof HTMLTextAreaElement) {
      if (el.disabled || el.readOnly) continue;
      const labels = labelsFor(el);
      controls.push({ el, kind: "textarea", labels, required: isRequired(el, labels), choices: [] });
    } else if (el instanceof HTMLSelectElement) {
      if (el.disabled) continue;
      const labels = labelsFor(el);
      const choices = [...el.options]
        .filter((option) => option.value !== "" && !option.disabled)
        .map((option) => ({ label: option.textContent?.trim() ?? "", value: option.value, el: option as HTMLElement }));
      controls.push({ el, kind: "select", labels, required: isRequired(el, labels), choices });
    } else {
      const labels = labelsFor(el);
      controls.push({ el, kind: "combobox", labels, required: isRequired(el, labels), choices: [] });
    }
  }

  for (const [key, members] of groups) {
    const first = members[0];
    if (!first) continue;
    const single = key.startsWith("checkbox") && members.length === 1;
    const labels = single ? labelsFor(first) : groupLabel(first);
    controls.push({
      el: first,
      kind: key.startsWith("radio") ? "radio" : "checkbox",
      labels,
      required: members.some((member) => member.required) || isRequired(first, labels),
      choices: members.map((member) => ({ label: choiceLabel(member), value: member.value, el: member })),
    });
  }
  return controls;
}

export function isEmpty(control: Control): boolean {
  const el = control.el;
  if (control.kind === "radio" || control.kind === "checkbox") {
    return !control.choices.some((choice) => (choice.el as HTMLInputElement).checked);
  }
  if (control.kind === "rich") return !(el.textContent ?? "").trim();
  if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement) {
    return !el.value.trim();
  }
  const shown = (el.textContent ?? "").trim();
  return !shown || normalize(shown) === normalize(el.getAttribute("placeholder") ?? el.getAttribute("data-placeholder") ?? "");
}

export function describe(control: Control): string {
  const label = control.labels[0]?.text ?? control.el.getAttribute("name") ?? control.kind;
  return label.replace(/[*＊]/g, "").replace(/\s+/g, " ").trim();
}
