import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import type { BrowserContext, Page } from "@playwright/test";
import { test as base, chromium, expect } from "@playwright/test";
import { start } from "../fixtures/server.mjs";

export const JOB = {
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
  apply_url: "https://careers.example/a/Ab3xK9",
  company: "DigiNow",
  locale: "fa",
};

type Running = Awaited<ReturnType<typeof start>>;

export interface Rig {
  context: BrowserContext;
  server: Running;
  options: Page;
  extensionId: string;
  pair: () => Promise<void>;
  poll: () => Promise<void>;
  queue: (task: Record<string, unknown>) => Promise<{ id: string }>;
  set: (values: Record<string, unknown>) => Promise<void>;
  state: () => Promise<Record<string, any>>;
  result: (id: string) => Promise<Record<string, unknown>>;
  signIn: (host: string) => Promise<void>;
}

async function optionsPage(context: BrowserContext, extensionId: string): Promise<Page> {
  const url = `chrome-extension://${extensionId}/options.html`;
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const open = context.pages().find((page) => page.url().startsWith(url));
    if (open) {
      await open.waitForLoadState("load");
      await open.waitForSelector("#app > *");
      return open;
    }
    await new Promise((done) => setTimeout(done, 150));
  }
  const page = await context.newPage();
  await page.goto(url);
  await page.waitForSelector("#app > *");
  return page;
}

export const test = base.extend<{ rig: Rig }>({
  rig: async ({}, use) => {
    const server = await start();
    const profile = mkdtempSync(join(tmpdir(), "resana-overlay-"));
    const dist = resolve(import.meta.dirname, "../dist");
    const context = await chromium.launchPersistentContext(profile, {
      ...(process.env.OVERLAY_CHROMIUM ? { executablePath: process.env.OVERLAY_CHROMIUM } : { channel: "chromium" }),
      headless: process.env.OVERLAY_HEADED !== "1",
      ignoreHTTPSErrors: true,
      viewport: { width: 1280, height: 900 },
      args: [
        `--disable-extensions-except=${dist}`,
        `--load-extension=${dist}`,
        `--host-resolver-rules=${server.resolverRules}`,
        "--ignore-certificate-errors",
        "--no-sandbox", "--no-proxy-server",
      ],
    });
    const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
    const extensionId = worker.url().split("/")[2] ?? "";
    const options = await optionsPage(context, extensionId);
    const api = async (path: string, body?: unknown) => {
      const res = await fetch(`${server.coreUrl}${path}`, {
        method: body === undefined ? "GET" : "POST",
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      return res.json();
    };
    const rig: Rig = {
      context,
      server,
      options,
      extensionId,
      pair: async () => {
        await options.fill("#core", server.coreUrl);
        await options.fill("#code", "123-456-789");
        await options.click("#pair button[type=submit]");
        await expect(options.getByRole("heading", { name: "This browser is connected" })).toBeVisible();
      },
      poll: async () => {
        await options.evaluate(() => chrome.runtime.sendMessage({ type: "poll" }));
      },
      queue: (task) => api("/__test/task", task),
      set: async (values) => {
        await api("/__test/set", values);
      },
      state: () => api("/__test/state"),
      result: async (id) => {
        let found: Record<string, unknown> | undefined;
        await expect
          .poll(
            async () => {
              const store = await api("/__test/state");
              found = (store.results as Record<string, unknown>[]).filter((item) => item.id === id).at(-1);
              return found?.outcome ?? null;
            },
            { timeout: 45_000, intervals: [300] },
          )
          .not.toBeNull();
        return found ?? {};
      },
      signIn: async (host) => {
        await context.addCookies([{ name: "sid", value: "ok", domain: host, path: "/", secure: true, httpOnly: true, sameSite: "Lax" }]);
      },
    };
    await use(rig);
    await context.close();
    await server.close();
    rmSync(profile, { recursive: true, force: true });
  },
});

export { expect };
