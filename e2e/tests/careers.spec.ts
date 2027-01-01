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

  test("a résumé picked before hydration is uploaded once and can be removed @mobile", async ({ page }) => {
    await page.goto(`${urls.careers}/c/${site}`);
    await page.getByText(demoRole).first().click();
    const apply = await page.getByRole("link", { name: "Apply" }).first().evaluate((link) => (link as HTMLAnchorElement).href);
    const form = await page.context().newPage();
    let release!: () => void;
    const blocked = new Promise<void>((resolve) => {
      release = resolve;
    });
    let held = 0;
    const uploads: string[] = [];
    form.on("request", (request) => {
      const path = new URL(request.url()).pathname;
      if ((path === "/api/uploads" && request.method() === "POST") || (path.startsWith("/api/uploads/") && request.method() === "PUT")) {
        uploads.push(request.method());
      }
    });
    await form.route("**/*", async (route) => {
      if (route.request().resourceType() === "script") {
        held += 1;
        await blocked;
      }
      await route.continue();
    });
    const picker = form.locator('input[type="file"]');
    const receipt = form.locator('input[name="resume_upload_id"]');
    try {
      await form.goto(apply, { waitUntil: "commit" });
      await expect.poll(() => held).toBeGreaterThan(0);
      await picker.setInputFiles(path.join(import.meta.dirname, "..", "fixtures", "resume.pdf"));
      await expect(picker).toHaveAttribute("name", "resume");
      expect(await picker.evaluate((node) => {
        const input = node as HTMLInputElement;
        const value = input.form && new FormData(input.form).get("resume");
        return value instanceof File ? value.name : null;
      })).toBe("resume.pdf");
      await expect(receipt).toHaveCount(0);
      expect(uploads).toEqual([]);
    } finally {
      release();
    }

    await expect(form.getByText("Uploaded: resume.pdf")).toBeVisible({ timeout: 60_000 });
    await expect(receipt).toHaveValue(/\S+/);
    await expect(form.locator('input[name="resume_name"]')).toHaveValue("resume.pdf");
    await expect(form.locator('input[name="resume_type"]')).toHaveValue("application/pdf");
    await expect(form.locator('input[name="resume_size"]')).toHaveValue(/^[1-9]\d*$/);
    expect(await picker.evaluate((node) => {
      const input = node as HTMLInputElement;
      return input.form && new FormData(input.form).has("resume");
    })).toBe(false);
    await form.locator("input[name=name]").fill("Dara Kamali");
    await expect(form.getByText("Your browser is verified.")).toBeVisible({ timeout: 90_000 });
    expect(uploads).toEqual(["POST", "PUT"]);

    await form.getByRole("button", { name: "Remove résumé" }).click();
    await expect(picker).toBeFocused();
    await expect(picker).toHaveValue("");
    await expect(picker).toHaveAttribute("name", "resume");
    await expect(form.locator('input[name^="resume_"]')).toHaveCount(0);
    expect(uploads).toEqual(["POST", "PUT"]);
    await form.close();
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
