import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const urls = {
  web: process.env.WEB_URL ?? "http://localhost:3000",
  careers: process.env.CAREERS_URL ?? "http://localhost:3100",
  mailpit: process.env.MAILPIT_URL ?? "http://localhost:8025",
};

export const site = process.env.CAREERS_SITE ?? "diginow";

export const owner = {
  email: process.env.OWNER_EMAIL ?? "negar@demo.kadr.local",
  password: process.env.OWNER_PASSWORD ?? "Kadr-Demo-Pass-2026",
};

export function unique(prefix: string): string {
  return `${prefix}.${Date.now().toString(36)}${Math.floor(Math.random() * 1e6).toString(36)}`;
}

export async function expectAccessible(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

interface MailSummary {
  ID: string;
  Subject: string;
}

export async function waitForMail(to: string, timeoutMs = 120_000, contains = ""): Promise<{ subject: string; text: string }> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const res = await fetch(`${urls.mailpit}/api/v1/search?query=${encodeURIComponent(`to:${to}`)}&limit=10`);
    const found = (await res.json()) as { messages?: MailSummary[] };
    for (const item of found.messages ?? []) {
      const message = (await (await fetch(`${urls.mailpit}/api/v1/message/${item.ID}`)).json()) as { Text?: string };
      if (message.Text && message.Text.replace(/\s+/g, " ").includes(contains)) return { subject: item.Subject, text: message.Text };
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  throw new Error(`no email reached ${to}`);
}

export const demoRole = "Senior Python Backend Engineer";

export async function chooseDemoRole(page: Page, label = "Job"): Promise<void> {
  const job = page.getByRole("combobox", { name: label, exact: true });
  await job.fill(demoRole);
  await page.getByRole("option").filter({ hasText: demoRole }).click();
  await expect(job).toHaveValue(demoRole);
}

export async function signInToKadr(page: Page): Promise<void> {
  await page.goto(`${urls.web}/signin`);
  const intro = page.getByRole("region").filter({ has: page.getByRole("heading", { level: 1 }) });
  await intro.getByRole("link", { name: "Sign in with Resana", exact: true }).click();
  await page.locator("#email").fill(owner.email);
  await page.locator("#password").fill(owner.password);
  await page.locator("form[action='/signin'] button[type=submit]").click();
  const allow = page.locator("button[name=decision][value=allow]");
  const returned = (url: URL) =>
    url.origin === new URL(urls.web).origin && !url.pathname.includes("signin") && !url.pathname.startsWith("/api/auth/");
  await expect.poll(async () => returned(new URL(page.url())) || (await allow.isVisible())).toBe(true);
  if (!returned(new URL(page.url()))) await allow.click();
  await page.waitForURL(returned);
}
