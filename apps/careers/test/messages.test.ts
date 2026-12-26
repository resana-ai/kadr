import { describe, expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

function keys(value: unknown, prefix = ""): string[] {
  if (value && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>).flatMap(([key, child]) => keys(child, prefix ? `${prefix}.${key}` : key));
  }
  return [prefix];
}

function placeholders(text: string): string[] {
  return [...text.matchAll(/(?<!(?:=\d+|zero|one|two|few|many|other)\s)\{(\w+)(?=[,}])/g)].map((match) => match[1] as string).sort();
}

describe("careers messages", () => {
  it("have the same keys in English and Persian", () => {
    expect(keys(fa).sort()).toEqual(keys(en).sort());
  });

  it("use the same placeholders in both languages", () => {
    const flat = (tree: unknown) => Object.fromEntries(keys(tree).map((key) => [key, key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)[part], tree)]));
    const english = flat(en);
    const persian = flat(fa);
    for (const [key, text] of Object.entries(english)) {
      expect(placeholders(String(persian[key])), key).toEqual(placeholders(String(text)));
    }
  });

  it("keep Persian copy in Persian", () => {
    const persian = keys(fa).length;
    expect(persian).toBeGreaterThan(50);
    expect(JSON.stringify(fa)).toMatch(/[؀-ۿ]/);
  });
});
