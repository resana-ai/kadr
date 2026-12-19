import { visible } from "./fields";
import { setRich, setText } from "./fill";

const COMPOSERS = [
  ".msg-form__contenteditable",
  ".input-message-input",
  "#editable-message-text",
  "[contenteditable='true'][role='textbox']",
  "[contenteditable='true'][aria-label]",
  "textarea[placeholder]",
  "textarea",
];

export function findComposer(doc: Document): HTMLElement | null {
  for (const selector of COMPOSERS) {
    const candidates = [...doc.querySelectorAll<HTMLElement>(selector)].filter((el) => visible(el) && !el.closest("[data-resana-overlay]"));
    const last = candidates[candidates.length - 1];
    if (last) return last;
  }
  return null;
}

export function insertMessage(el: HTMLElement, text: string): boolean {
  if (el instanceof HTMLTextAreaElement || el instanceof HTMLInputElement) return setText(el, text);
  return setRich(el, text);
}
