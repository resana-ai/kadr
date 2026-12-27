import { createTranslator, IntlErrorCode } from "next-intl";
import { describe, expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

function flatten(tree: unknown, prefix = ""): Record<string, string> {
  if (tree && typeof tree === "object") {
    return Object.assign({}, ...Object.entries(tree as Record<string, unknown>).map(([key, child]) => flatten(child, prefix ? `${prefix}.${key}` : key)));
  }
  return { [prefix]: String(tree) };
}

function placeholders(text: string): string[] {
  return [...text.matchAll(/(?<!(?:=\d+|zero|one|two|few|many|other)\s)\{(\w+)(?=[,}])/g)].map((match) => match[1] as string).sort();
}

describe("recruiter app messages", () => {
  const english = flatten(en);
  const persian = flatten(fa);

  it("have the same keys in English and Persian", () => {
    expect(Object.keys(persian).sort()).toEqual(Object.keys(english).sort());
  });

  it("use the same placeholders", () => {
    for (const [key, text] of Object.entries(english)) {
      expect(placeholders(persian[key] ?? ""), key).toEqual(placeholders(text));
    }
  });

  it("parse as ICU messages", () => {
    for (const [locale, messages, flat] of [["en", en, english], ["fa", fa, persian]] as const) {
      const broken: string[] = [];
      const t = createTranslator({
        locale,
        messages,
        onError: (error) => {
          if (error.code === IntlErrorCode.INVALID_MESSAGE) broken.push(error.message);
        },
      });
      const values = new Proxy({}, { get: () => 1, has: () => true });
      for (const key of Object.keys(flat)) t(key as never, values as never);
      expect(broken, locale).toEqual([]);
    }
  });

  it("have no empty strings", () => {
    for (const [key, text] of [...Object.entries(english), ...Object.entries(persian)]) {
      expect(text.trim(), key).not.toBe("");
    }
  });
});
