import { describe, expect, it } from "vitest";
import { answerValue, missingField, questionKey, toAsciiDigits } from "@/lib/apply";
import type { FormQuestion } from "@/lib/types";

const question = (overrides: Partial<FormQuestion>): FormQuestion =>
  ({ id: "q1", label: { en: "Years", fa: "سال" }, type: "text", required: false, ...overrides }) as FormQuestion;

const valid = { name: "Sara Rezaei", phone: "0912 345 6789", email: "sara@example.com", ai_notice_seen: "yes" };

describe("toAsciiDigits", () => {
  it("converts Persian and Arabic-Indic digits", () => {
    expect(toAsciiDigits("۰۹۱۲۳۴۵۶۷۸۹")).toBe("09123456789");
    expect(toAsciiDigits("٠١٢٣")).toBe("0123");
    expect(toAsciiDigits("abc 42")).toBe("abc 42");
  });
});

describe("answerValue", () => {
  it("parses answers by question type", () => {
    expect(answerValue(question({ type: "yes_no" }), "yes")).toBe(true);
    expect(answerValue(question({ type: "yes_no" }), "no")).toBe(false);
    expect(answerValue(question({ type: "number" }), "۵")).toBe(5);
    expect(answerValue(question({ type: "number" }), "five")).toBeNull();
    expect(answerValue(question({ type: "text" }), "  hello ")).toBe("hello");
    expect(answerValue(question({ type: "text" }), "   ")).toBeNull();
  });
});

describe("missingField", () => {
  const context = { questions: [] as FormQuestion[], required: ["email", "resume"] };

  it("accepts a complete application", () => {
    expect(missingField(context, valid, true)).toBeNull();
  });

  it("reports the first missing field in form order", () => {
    expect(missingField(context, { ...valid, name: "S" }, true)).toBe("name");
    expect(missingField(context, { ...valid, phone: "۰۹۱۲" }, true)).toBe("phone");
    expect(missingField(context, { ...valid, email: "not-an-email" }, true)).toBe("email");
    expect(missingField(context, valid, false)).toBe("resume");
    expect(missingField(context, { ...valid, ai_notice_seen: "" }, true)).toBe("consent");
  });

  it("requires answers to required questions", () => {
    const withQuestion = { questions: [question({ required: true })], required: [] };
    expect(missingField(withQuestion, valid, false)).toBe("question");
    expect(missingField(withQuestion, { ...valid, [questionKey("q1")]: "4" }, false)).toBeNull();
  });
});
