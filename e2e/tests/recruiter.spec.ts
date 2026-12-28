import { expect, test } from "@playwright/test";
import { expectAccessible, signInToKadr, urls } from "./support";

test.describe("recruiter app", () => {
  test("signs in with Resana and lands on an English dashboard", async ({ page }) => {
    await signInToKadr(page);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    await page.goto(`${urls.web}/jobs`);
    await expect(page.getByText("Senior Python Backend Engineer").first()).toBeVisible();
    await expect(page.getByText("Product Designer").first()).toBeVisible();
    await expectAccessible(page);
  });

  test("opens a job pipeline with its stages", async ({ page }) => {
    await signInToKadr(page);
    await page.goto(`${urls.web}/jobs`);
    await page.getByText("Senior Python Backend Engineer").first().click();
    await page.waitForURL(/\/jobs\/job_[0-9A-Z]+/);
    const id = page.url().match(/jobs\/(job_[0-9A-Z]+)/)?.[1];
    await page.goto(`${urls.web}/jobs/${id}/pipeline`);
    await expect(page.getByText("Screening").first()).toBeVisible();
    await expect(page.getByText("Technical interview").first()).toBeVisible();
    await expectAccessible(page);
  });

  test("switches the whole app to Persian", async ({ page }) => {
    await signInToKadr(page);
    await page.goto(`${urls.web}/fa/jobs`);
    await expect(page.locator("html")).toHaveAttribute("lang", "fa");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.getByText("آگهی‌ها").first()).toBeVisible();
  });
});
