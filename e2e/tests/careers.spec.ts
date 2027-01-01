import path from "node:path";
import { expect, test } from "@playwright/test";
import { demoRole, expectAccessible, site, unique, urls, waitForMail } from "./support";

test.describe("careers site", () => {
  test("English is the default and lists every open role @mobile", async ({ page }) => {
    await page.goto(`${urls.careers}/c/${site}`);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Build products millions of people use every day");
    const roles = page.locator(`a[href*="/c/${site}/jobs/"]`);
    await expect(roles.first()).toBeVisible();
    expect(await roles.count()).toBeGreaterThanOrEqual(3);
    await expect(page.getByText("Senior Python Backend Engineer").first()).toBeVisible();
    await expectAccessible(page);
  });

  test("Persian is one switch away and reads right to left @mobile", async ({ page }) => {
    await page.goto(`${urls.careers}/c/${site}`);
    await page.getByRole("link", { name: "Show in Persian" }).click();
    await page.waitForURL(`**/fa/c/${site}**`);
    await expect(page.locator("html")).toHaveAttribute("lang", "fa");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("دیجی‌نو");
    await expectAccessible(page);
  });

  test("a job page carries structured data for search engines", async ({ page }) => {
    await page.goto(`${urls.careers}/c/${site}`);
    await page.getByText("Senior Python Backend Engineer").first().click();
    const ld = JSON.parse((await page.locator('script[type="application/ld+json"]').textContent()) ?? "{}");
    expect(ld["@type"]).toBe("JobPosting");
    expect(ld.title).toBe("Senior Python Backend Engineer");
    expect(ld.inLanguage).toBe("en");
    expect(ld.hiringOrganization.name).toBe("DigiNow");
    await expectAccessible(page);
  });

  test("a candidate applies with a résumé and follows the application from the emailed link", async ({ page }) => {
    const email = `${unique("candidate")}@example.com`;
    await page.goto(`${urls.careers}/c/${site}`);
    await page.getByText("Senior Python Backend Engineer").first().click();
    await page.getByRole("link", { name: "Apply" }).first().click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Apply for \u2068${demoRole}\u2069`);
    await page.locator("input[name=name]").fill("Dara Kamali");
    await page.locator("input[name=phone]").fill(`0912${Math.floor(1_000_000 + Math.random() * 8_999_999)}`);
    await page.locator("input[name=email]").fill(email);
    await page.locator("input[type=file]").setInputFiles(path.join(import.meta.dirname, "..", "fixtures", "resume.pdf"));
    await expect(page.getByText("Uploaded: resume.pdf")).toBeVisible({ timeout: 60_000 });
    await page.locator("input[name=ai_notice_seen]").check();
    await expect(page.getByText("Your browser is verified.")).toBeVisible({ timeout: 90_000 });
    await expectAccessible(page);
    await page.getByRole("button", { name: "Send application" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Your application is in");

    const mail = await waitForMail(email);
    expect(mail.subject).toContain("We received your application");
    const link = mail.text.match(/https?:\/\/\S+\/p\/[A-Za-z0-9_-]{20,}/)?.[0];
    expect(link, mail.text).toBeTruthy();
    expect(link).not.toContain("/fa/p/");
    await page.goto(link as string);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Your application for “Senior Python Backend Engineer” at DigiNow");
    await expect(page.getByRole("region", { name: "Application status" })).toBeVisible();
    await expectAccessible(page);
  });
});
