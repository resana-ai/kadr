"use client";

import { type RefObject, useEffect, useSyncExternalStore } from "react";

const PREFIX = "kadr-apply:";

type Control = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;

export function draftKey(id: string): string {
  return `${PREFIX}${id}`;
}

export function clearDraft(id: string): void {
  try {
    localStorage.removeItem(draftKey(id));
  } catch {
    return;
  }
}

function readDraft(id: string): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(draftKey(id)) ?? "{}") as Record<string, string>;
  } catch {
    return {};
  }
}

function textControl(element: HTMLFormElement, name: string): Control | null {
  const input = element.elements.namedItem(name);
  if (!(input instanceof HTMLInputElement || input instanceof HTMLTextAreaElement || input instanceof HTMLSelectElement)) return null;
  if (input instanceof HTMLInputElement && ["checkbox", "radio", "file", "hidden"].includes(input.type)) return null;
  return input;
}

const noop = () => () => undefined;

export function useDraft(form: RefObject<HTMLFormElement | null>, id: string, fields: string[], enabled: boolean): boolean {
  const hasDraft = useSyncExternalStore(
    noop,
    () => Object.keys(readDraft(id)).length > 0,
    () => false,
  );
  useEffect(() => {
    const element = form.current;
    if (!element || !enabled) return;
    const saved = readDraft(id);
    for (const name of fields) {
      const control = textControl(element, name);
      if (control && saved[name] && !control.value) control.value = saved[name];
    }
    const save = () => {
      const data: Record<string, string> = {};
      for (const name of fields) {
        const control = textControl(element, name);
        if (control?.value) data[name] = control.value;
      }
      try {
        localStorage.setItem(draftKey(id), JSON.stringify(data));
      } catch {
        return;
      }
    };
    element.addEventListener("input", save);
    return () => element.removeEventListener("input", save);
  }, [form, id, fields, enabled]);
  return hasDraft && enabled;
}
