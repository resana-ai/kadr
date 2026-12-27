import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { JobPayload } from "../src/shared/types";

export function page(site: string, file: string): void {
  const raw = readFileSync(resolve(import.meta.dirname, "../fixtures/sites", site, file), "utf8");
  const body = /<body[^>]*>([\s\S]*)<\/body>/.exec(raw)?.[1] ?? raw;
  document.body.innerHTML = body.replace(/\{\{[A-Z_]+\}\}/g, "");
}

export const JOB: JobPayload = {
  id: "job_1",
  title: "توسعه‌دهنده‌ی ارشد بک‌اند",
  description: "## درباره‌ی نقش\nبرای تیم پرداخت به یک توسعه‌دهنده‌ی بک‌اند نیاز داریم.\n\n## وظایف\n- طراحی سرویس با **FastAPI**\n- نگه‌داری زیرساخت",
  requirements: ["حداقل سه سال تجربه", "تسلط بر Python"],
  city: "Tehran",
  employment_type: "full_time",
  remote_type: "hybrid",
  seniority: "senior",
  skills: ["Python", "FastAPI", "PostgreSQL"],
  salary: { min: 600_000_000, max: 900_000_000, currency: "IRR", period: "monthly" },
  headcount: 2,
  apply_url: "https://careers.example/a/Ab3xK9",
  company: "DigiNow",
  locale: "fa",
};

export const value = (selector: string) => (document.querySelector(selector) as HTMLInputElement).value;
