import { mkdirSync } from "node:fs";
import path from "node:path";
import { devices, expect, test, type Page } from "@playwright/test";
import { chooseDemoRole, demoRole as role, signInToKadr, site, unique, urls } from "./support";

const media = path.join(import.meta.dirname, "..", "..", "docs", "media");
const videos = path.join(import.meta.dirname, "..", "test-results", "videos");
const resume = path.join(import.meta.dirname, "..", "fixtures", "resume.pdf");

mkdirSync(media, { recursive: true });
mkdirSync(videos, { recursive: true });

test.beforeAll(async ({ browser }) => {
  const page = await browser.newPage();
  try {
    await signInToKadr(page);
    const applicants = [
      ["Leila Mehr", "Backend engineer", "referral"],
      ["Arman Rad", "Python developer", "manual"],
      ["Sara Omid", "Data engineer", "email"],
    ] as const;
    for (const [name, headline, source] of applicants) {
      await page.goto(`${urls.web}/quick-add`);
      await chooseDemoRole(page);
      await page.getByLabel("Full name").fill(name);
      await page.getByLabel("Email", { exact: true }).fill(`${unique("demo")}@example.com`);
      await page.getByLabel("Headline").fill(headline);
      await page.getByLabel("How did you meet?").selectOption(source);
      await page.getByLabel("Résumé (optional)").setInputFiles(resume);
      await page.getByRole("button", { name: "Add candidate" }).click();
      await expect(page.getByRole("link", { name: "Open in pipeline" })).toBeVisible();
    }
  } finally {
    await page.close();
  }
});

async function settle(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle", { timeout: 10_000 }).catch(() => undefined);
  await page.evaluate(() => document.fonts.ready.then(() => true));
}

async function openPipeline(page: Page): Promise<string> {
  await page.goto(`${urls.web}/jobs`);
  await page.getByText(role).first().click();
  await page.waitForURL(/\/jobs\/job_[0-9A-Z]+/);
  const id = page.url().match(/jobs\/(job_[0-9A-Z]+)/)?.[1] as string;
  await page.goto(`${urls.web}/jobs/${id}/pipeline`);
  await expect(page.locator("ul[aria-label] li button[aria-label]").first()).toBeVisible();
  await settle(page);
  return id;
}

async function openFirstCard(page: Page): Promise<void> {
  const cards = page.locator("ul[aria-label] li");
  const banded = cards.filter({ has: page.getByText("A", { exact: true }) });
  const named = banded.filter({ hasNot: page.locator("svg.lucide-lock") });
  const card = (await named.count()) > 0 ? named.first() : (await banded.count()) > 0 ? banded.first() : cards.first();
  await card.locator("button[aria-label]").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await settle(page);
}

test.describe("screenshots", () => {
  test.use({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });

  for (const colorScheme of ["light", "dark"] as const) {
    test(`recruiter pipeline (${colorScheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
      await signInToKadr(page);
      await openPipeline(page);
      await page.screenshot({ path: path.join(media, `screenshot-${colorScheme}.png`) });
      await openFirstCard(page);
      await page.screenshot({ path: path.join(media, `screenshot-evidence-${colorScheme}.png`) });
    });

    test(`careers site (${colorScheme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
      await page.goto(`${urls.careers}/c/${site}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await settle(page);
      await page.screenshot({ path: path.join(media, `screenshot-careers-${colorScheme}.png`) });
    });
  }

  test("dashboard and reports", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await signInToKadr(page);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await settle(page);
    await page.screenshot({ path: path.join(media, "screenshot-dashboard.png") });
    await page.goto(`${urls.web}/reports`);
    await expect(page.getByRole("heading", { level: 1, name: "Reports" })).toBeVisible();
    await settle(page);
    await page.screenshot({ path: path.join(media, "screenshot-reports.png") });
  });

  test("compare candidates", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await signInToKadr(page);
    const id = await openPipeline(page);
    const cards = await page.evaluate(async (job) => {
      const res = await fetch(`/api/kadr/v1/jobs/${job}/applications?limit=100&status=active`);
      if (!res.ok) throw new Error(`Applications could not be loaded (${res.status})`);
      return ((await res.json()) as { items: { id: string; band: string | null }[] }).items;
    }, id);
    const bands = ["A", "B", "C"];
    const screened = cards.filter((card) => card.band !== null && bands.includes(card.band));
    const onePerBand = bands.flatMap((band) => screened.filter((card) => card.band === band).slice(0, 1));
    const picked = [
      ...onePerBand,
      ...screened.filter((card) => !onePerBand.includes(card)),
      ...cards.filter((card) => !screened.includes(card)),
    ].slice(0, 3);
    expect(picked.length).toBeGreaterThanOrEqual(2);
    await page.goto(`${urls.web}/jobs/${id}/compare?ids=${picked.map((card) => card.id).join(",")}`);
    await expect(page.getByRole("heading", { name: "Compare candidates" })).toBeVisible();
    await expect(page.getByRole("table").locator('thead th[scope="col"]')).toHaveCount(picked.length + 1);
    await settle(page);
    const height = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.setViewportSize({ width: 1280, height });
    await settle(page);
    await page.screenshot({ path: path.join(media, "screenshot-compare.png") });
  });
});

test.describe("mobile", () => {
  const { defaultBrowserType: _browser, ...phone } = devices["Pixel 7"];
  test.use(phone);

  test("careers, job and pipeline on a phone", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`${urls.careers}/c/${site}`);
    await settle(page);
    await page.screenshot({ path: path.join(media, "mobile-careers.png") });
    await page.getByText(role).first().click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText(role);
    await settle(page);
    await page.screenshot({ path: path.join(media, "mobile-job.png") });
    await page.context().clearCookies();
    await signInToKadr(page);
    await openPipeline(page);
    await page.screenshot({ path: path.join(media, "mobile-pipeline.png") });
  });
});

test.describe("flows", () => {
  test.use({ viewport: { width: 960, height: 600 } });

  test.afterEach(async ({ page }, info) => {
    const name = info.title.split(":")[0] as string;
    const video = page.video();
    await page.close();
    await video?.saveAs(path.join(videos, `${name}.webm`));
  });

  test("demo-apply: a candidate finds a role and applies in under a minute", async ({ page }) => {
    await page.goto(`${urls.careers}/c/${site}`);
    await page.waitForTimeout(800);
    await page.getByText(role).first().click();
    await page.waitForTimeout(800);
    await page.getByRole("link", { name: "Apply" }).first().click();
    await page.locator("input[name=name]").pressSequentially("Dara Kamali", { delay: 40 });
    await page.locator("input[name=phone]").fill(`0912${Math.floor(1_000_000 + Math.random() * 8_999_999)}`);
    await page.locator("input[name=email]").fill(`${unique("demo")}@example.com`);
    await page.locator("input[type=file]").setInputFiles(resume);
    await expect(page.getByText("Uploaded: resume.pdf")).toBeVisible({ timeout: 60_000 });
    await page.locator("input[name=ai_notice_seen]").check();
    await expect(page.getByText("Your browser is verified.")).toBeVisible({ timeout: 90_000 });
    await page.getByRole("button", { name: "Send application" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Your application is in");
    await page.waitForTimeout(1500);
  });

  test("demo-pipeline: the team reviews evidence and moves a candidate", async ({ page }) => {
    await signInToKadr(page);
    await openPipeline(page);
    await page.waitForTimeout(800);
    await openFirstCard(page);
    await page.waitForTimeout(1500);
    await page.getByRole("tab", { name: "Résumé" }).click();
    await page.waitForTimeout(1200);
    await page.getByRole("tab", { name: "Notes and votes" }).click();
    await page.getByRole("button", { name: "Yes", exact: true }).click();
    await page.waitForTimeout(1500);
  });

  test("demo-careers: a recruiter rewrites the careers headline and publishes it", async ({ page }) => {
    await signInToKadr(page);
    await page.goto(`${urls.web}/careers-builder`);
    await expect(page.getByRole("heading", { level: 1, name: "Careers site" })).toBeVisible();
    await page.waitForTimeout(800);
    const headline = page.getByLabel("Headline");
    await headline.fill("");
    await headline.pressSequentially("Build products millions of people use every day", { delay: 30 });
    await page.waitForTimeout(800);
    await page.getByRole("button", { name: "Publish" }).click();
    await expect(page.getByText(/Published version \d+/).first()).toBeVisible();
    await page.waitForTimeout(1200);
    await page.goto(`${urls.careers}/c/${site}`);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Build products millions of people use every day");
    await page.waitForTimeout(2000);
  });
});
