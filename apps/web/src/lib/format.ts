import type { Band } from "./types";

export const BAND_TONE: Record<Band, "success" | "sky" | "copper" | "neutral"> = {
  A: "success",
  B: "sky",
  C: "copper",
  insufficient: "neutral",
};

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0])
    .join("");
}

export function plural(count: number, one: string, many: string): string {
  return count === 1 ? one : many;
}

export function percent(part: number, whole: number): number {
  return whole ? Math.round((part / whole) * 100) : 0;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

export function stageName(stage: { name: string; name_en?: string | null }, locale: string): string {
  return locale === "en" ? stage.name_en || stage.name : stage.name;
}
