import type { FormQuestion } from "./types";

export interface ApplyContext {
  jobId: string;
  company: string;
  slug: string;
  locale: "fa" | "en";
  questions: FormQuestion[];
  required: string[];
  tracking: string;
  referral: string;
}

export interface ApplyState {
  status: "idle" | "error";
  error?: string;
  field?: string;
  values: Record<string, string>;
}

export const TEXT_FIELDS = ["name", "phone", "email", "city", "cover_letter", "linkedin", "portfolio"] as const;

export function questionKey(id: string): string {
  return `q_${id}`;
}

export function toAsciiDigits(value: string): string {
  return value.replace(/[۰-۹٠-٩]/g, (digit) => {
    const persian = "۰۱۲۳۴۵۶۷۸۹".indexOf(digit);
    return String(persian >= 0 ? persian : "٠١٢٣٤٥٦٧٨٩".indexOf(digit));
  });
}

export function answerValue(question: FormQuestion, raw: string): unknown {
  const value = raw.trim();
  if (!value) return null;
  if (question.type === "yes_no") return value === "yes";
  if (question.type === "number") {
    const parsed = Number(toAsciiDigits(value));
    return Number.isFinite(parsed) ? parsed : null;
  }
  return value;
}

export function missingField(context: Pick<ApplyContext, "questions" | "required">, values: Record<string, string>, hasResume: boolean): string | null {
  if ((values.name ?? "").trim().length < 2) return "name";
  if (toAsciiDigits(values.phone ?? "").replace(/\D/g, "").length < 10) return "phone";
  if (context.required.includes("email") && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(values.email ?? "")) return "email";
  if (context.required.includes("resume") && !hasResume) return "resume";
  if (values.ai_notice_seen !== "yes") return "consent";
  for (const question of context.questions) {
    if (question.required && question.type !== "file" && !(values[questionKey(question.id)] ?? "").trim()) return "question";
  }
  return null;
}
