import { describe, expect, it } from "vitest";
import { isRtl, paragraphs, salaryText } from "@/lib/format";

describe("salaryText", () => {
  it("formats ranges in toman for each locale", () => {
    const salary = { min: { amount: 900_000_000, currency: "IRR" }, max: { amount: 1_300_000_000, currency: "IRR" }, period: "monthly", visible: true };
    const english = salaryText(salary as never, "en", "per month");
    expect(english).toBe("90M toman – 130M toman per month");
    const persian = salaryText(salary as never, "fa", "در ماه");
    expect(persian).toMatch(/[۰-۹]/);
    expect(persian?.endsWith("در ماه")).toBe(true);
  });

  it("returns nothing without amounts", () => {
    expect(salaryText(null, "en", "per month")).toBeNull();
    expect(salaryText({ min: null, max: null, period: "monthly", visible: true } as never, "en", "per month")).toBeNull();
  });
});

describe("text helpers", () => {
  it("splits paragraphs and knows the direction", () => {
    expect(paragraphs("one\n\n two \n\n\nthree")).toEqual(["one", "two", "three"]);
    expect(paragraphs(null)).toEqual([]);
    expect(isRtl("fa")).toBe(true);
    expect(isRtl("en")).toBe(false);
  });
});
