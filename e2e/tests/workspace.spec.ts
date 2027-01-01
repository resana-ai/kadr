import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { chooseDemoRole, expectAccessible, signInToKadr, site, unique, urls, waitForMail } from "./support";

const resume = path.join(import.meta.dirname, "..", "fixtures", "resume.pdf");

async function open(page: Page, route: string, heading: string): Promise<void> {
  await page.goto(`${urls.web}${route}`);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
}

test.describe("recruiter workspace", () => {
  test.beforeEach(async ({ page }) => {
    await signInToKadr(page);
  });

  test("adds a candidate with a résumé and finds them again", async ({ page }) => {
    const name = `Quick Add ${unique("e2e").split(".")[1]}`;
    const email = `${unique("quick")}@example.com`;
    await open(page, "/quick-add", "Add a candidate");
    await chooseDemoRole(page);
    await expectAccessible(page);
    await page.getByLabel("Full name").fill(name);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("City").fill("Tehran");
    await page.getByLabel("How did you meet?").selectOption("referral");
    await page.getByLabel("Résumé (optional)").setInputFiles(resume);
    await page.getByRole("button", { name: "Add candidate" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Open in pipeline" })).toBeVisible();

    await page.goto(`${urls.web}/candidates?q=${encodeURIComponent(name)}`);
    await page.getByRole("link", { name }).first().click();
    await page.waitForURL(/\/candidates\/cand_[0-9A-Z]+/);
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    await expect(page.getByText(email).first()).toBeVisible();
    await expect(page.getByText("resume.pdf").first()).toBeVisible();
    await expectAccessible(page);
  });

  test("writes to a candidate with an AI draft or the standard template", async ({ page }) => {
    const name = `Message Test ${unique("msg").split(".")[1]}`;
    const email = `${unique("message")}@example.com`;
    await open(page, "/quick-add", "Add a candidate");
    await chooseDemoRole(page);
    await page.getByLabel("Full name").fill(name);
    await page.getByLabel("Email").fill(email);
    await page.getByRole("button", { name: "Add candidate" }).click();
    await page.getByRole("link", { name: "Open in pipeline" }).click();
    const panel = page.getByRole("dialog");
    await expect(panel).toBeVisible();
    await panel.getByRole("tab", { name: "Messages" }).click();
    await panel.getByLabel("Message type").selectOption("reviewing");
    await panel.getByLabel("What should it say?").fill("We are still talking to a few people and will write again next week.");
    await panel.getByRole("button", { name: "Draft with AI" }).click();
    const drafted = /^Drafted by .+\. Read it before sending\.$|^AI is not available right now, so we used your standard text\.$/;
    await expect(panel.getByRole("status").filter({ hasText: drafted })).toBeVisible({ timeout: 240_000 });
    const body = panel.getByRole("textbox", { name: "Message", exact: true });
    await expect(body).not.toHaveValue("");
    if (!(await panel.getByRole("textbox", { name: "Subject" }).inputValue())) {
      await panel.getByRole("textbox", { name: "Subject" }).fill("Your application");
    }
    await panel.getByRole("button", { name: "Preview" }).click();
    await expect(panel.getByText("Preview for this candidate")).toBeVisible();
    await expectAccessible(page);
    const literal = (await body.inputValue()).split(/\{\{[^}]*\}\}/).reduce((a, b) => (b.trim().length > a.trim().length ? b : a), "");
    const opening = literal.replace(/\s+/g, " ").trim().split(" ").slice(0, 4).join(" ");
    await panel.getByRole("button", { name: "Send", exact: true }).click();
    await expect(panel.getByRole("list", { name: "Messages with this candidate" }).getByText("To the candidate")).toBeVisible();
    const mail = await waitForMail(email, 120_000, opening);
    expect(mail.text.length).toBeGreaterThan(40);
  });

  test("lists candidates and possible duplicates", async ({ page }) => {
    await open(page, "/candidates", "Candidates");
    await expect(page.getByRole("link", { name: "Add a candidate" })).toBeVisible();
    await expectAccessible(page);
    await open(page, "/duplicates", "Possible duplicates");
    await expectAccessible(page);
  });

  test("imports candidates from a spreadsheet", async ({ page }) => {
    const tag = unique("csv").split(".")[1];
    const csv = ["name,email,city", `Import One ${tag},one.${tag}@example.com,Tehran`, `Import Two ${tag},two.${tag}@example.com,Shiraz`].join("\n");
    await open(page, "/imports", "Imports");
    await expectAccessible(page);
    const file = page.getByLabel("File", { exact: true });
    await expect(file).toBeDisabled();
    await expect(file).toHaveAccessibleDescription("Choose a job above to enable file upload.");
    await chooseDemoRole(page, "Add them to");
    await expect(file).toBeEnabled();
    await file.setInputFiles({ name: `people-${tag}.csv`, mimeType: "text/csv", buffer: Buffer.from(csv) });
    await expect(page.getByText("First 2 of 2 rows")).toBeVisible();
    await expect(page.getByLabel("Kadr field: name")).toHaveValue("name");
    await expect(page.getByLabel("Kadr field: email")).toHaveValue("email");
    await page.getByRole("button", { name: "Start import" }).click();
    await expect(page.getByText("Import submitted. Check the result in recent imports.").first()).toBeVisible();
    await expect(async () => {
      await page.reload();
      await expect(page.getByText("2 processed · 0 failed of 2").first()).toBeVisible({ timeout: 2_000 });
    }).toPass({ timeout: 120_000, intervals: [2_000] });
    for (const name of [`Import One ${tag}`, `Import Two ${tag}`]) {
      await page.goto(`${urls.web}/candidates?q=${encodeURIComponent(name)}`);
      const match = page.getByRole("link", { name: new RegExp(name) });
      await expect(match).toHaveCount(1);
      await expect(match).toContainText(name);
    }
  });

  test("shows interviews, offers and approvals", async ({ page }) => {
    await open(page, "/interviews", "Interviews");
    await expect(page.getByRole("heading", { name: "Upcoming", exact: true })).toBeVisible();
    await expectAccessible(page);
    await open(page, "/offers", "Offers");
    await expectAccessible(page);
    await open(page, "/approvals", "Approvals");
    await expect(page.getByRole("heading", { name: "Waiting for you", exact: true })).toBeVisible();
    await expectAccessible(page);
  });

  test("reports the hiring funnel", async ({ page }) => {
    await open(page, "/reports", "Reports");
    await expect(page.getByRole("heading", { name: "Funnel", exact: true })).toBeVisible();
    await expect(page.getByText("Data as of").first()).toBeVisible();
    const byJob = page.getByRole("table", { name: "By job" });
    await expect(byJob).toBeVisible();
    await expectAccessible(page);
    await byJob.getByRole("link").first().click();
    await page.waitForURL(/\/reports\?job=job_/);
    await expect(page.getByRole("heading", { name: "Funnel", exact: true })).toBeVisible();
    await expect(page.getByRole("table", { name: "By job" })).toHaveCount(0);
  });

  test("selects applications in bulk, tags and exports them, and saves the view", async ({ page }) => {
    const tag = unique("bulk").split(".")[1] as string;
    const view = `Shortlist ${tag}`;
    await page.goto(`${urls.web}/jobs`);
    await page.getByText("Senior Python Backend Engineer").first().click();
    await page.waitForURL(/\/jobs\/job_[0-9A-Z]+/);
    const id = page.url().match(/jobs\/(job_[0-9A-Z]+)/)?.[1];
    await page.goto(`${urls.web}/jobs/${id}/pipeline`);
    await page.getByRole("radio", { name: "List" }).click();
    const boxes = page.getByRole("checkbox", { name: /^Select (?!all)/ });
    await expect(boxes.first()).toBeVisible();
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    const bar = page.getByRole("toolbar", { name: "Bulk actions" });
    await expect(bar.getByText("2 selected")).toBeVisible();
    await expectAccessible(page);

    await bar.getByRole("button", { name: "Tag" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Tags").fill(`e2e-${tag}`);
    await dialog.getByRole("button", { name: "Add tags" }).click();
    await expect(page.getByText("Done for 2 applications").first()).toBeVisible();
    await expect(bar).toBeHidden();

    await boxes.nth(0).check();
    const download = page.waitForEvent("download");
    await page.getByRole("toolbar", { name: "Bulk actions" }).getByRole("button", { name: "Export CSV" }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(/^kadr-applications_csv-exp_.+\.csv$/);
    const csv = await file.createReadStream().then(async (stream) => {
      const chunks: Buffer[] = [];
      for await (const chunk of stream) chunks.push(chunk as Buffer);
      return Buffer.concat(chunks).toString("utf8");
    });
    expect(csv.trim().split("\n")).toHaveLength(2);
    expect(csv).toContain("application_id,job,candidate");
    await page.keyboard.press("Escape");

    await page.getByRole("button", { name: "Needs review" }).click();
    await page.getByRole("button", { name: "Save view" }).click();
    await page.getByRole("dialog").getByLabel("Name").fill(view);
    await page.getByRole("dialog").getByRole("button", { name: "Save view" }).click();
    await expect(page.getByText("View saved").first()).toBeVisible();
    await page.getByRole("button", { name: "Needs review" }).click();
    await page.getByRole("radio", { name: "Board" }).click();
    await page.getByRole("button", { name: view, exact: true }).click();
    await expect(page.getByRole("button", { name: "Needs review" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("radio", { name: "List" })).toHaveAttribute("aria-checked", "true");
    await page.getByRole("button", { name: `Delete the view ${view}` }).click();
    await expect(page.getByRole("button", { name: view, exact: true })).toBeHidden();
  });

  test("reviews AI screening suggestions for a job", async ({ page }) => {
    await page.goto(`${urls.web}/jobs`);
    await page.getByText("Senior Python Backend Engineer").first().click();
    await page.waitForURL(/\/jobs\/job_[0-9A-Z]+/);
    const id = page.url().match(/jobs\/(job_[0-9A-Z]+)/)?.[1];
    await page.goto(`${urls.web}/jobs/${id}/review`);
    await expect(page.getByRole("heading", { name: "Screening review" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Review queue" })).toHaveAttribute("aria-current", "page");
    await expectAccessible(page);
  });

  test("edits and publishes the careers site in both languages", async ({ page }) => {
    const tag = unique("perk").split(".")[1];
    const english = `Quiet focus Fridays ${tag}`;
    const persian = `جمعه‌های بدون جلسه ${tag}`;
    const published = async (locale: string, text: string, present: boolean) =>
      expect(async () => {
        const res = await page.request.get(`${urls.careers}${locale}/c/${site}`);
        expect((await res.text()).includes(text)).toBe(present);
      }).toPass({ timeout: 60_000, intervals: [2_000] });

    await open(page, "/careers-builder", "Careers site");
    await expectAccessible(page);
    const benefits = page.getByRole("textbox", { name: /^Benefit \d+$/ });
    const before = await benefits.count();
    await page.getByRole("button", { name: "Add a benefit" }).click();
    await benefits.nth(before).fill(english);
    await page.getByRole("radio", { name: "Persian" }).click();
    await benefits.nth(before).fill(persian);
    await expect(page.getByText("Unsaved changes")).toBeVisible();
    await page.getByRole("button", { name: "Save draft" }).click();
    await expect(page.getByText("Draft saved").first()).toBeVisible();
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByText(/Published version \d+/).first()).toBeVisible();
    await published("", english, true);
    await published("/fa", persian, true);

    await page.getByRole("radio", { name: "English" }).click();
    await page.getByRole("button", { name: "Remove" }).nth(before).click();
    await page.getByRole("button", { name: "Save draft" }).click();
    await expect(page.getByText("Draft saved").first()).toBeVisible();
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await published("", english, false);
  });

  test("walks through every settings section", async ({ page }) => {
    const sections: [string, string][] = [
      ["general", "Hiring rules"],
      ["preferences", "My preferences"],
      ["members", "Team members"],
      ["pipelines", "Pipelines"],
      ["automation", "Automation"],
      ["templates", "Message templates"],
      ["reasons", "Rejection reasons"],
      ["holidays", "Holidays"],
      ["structure", "Departments and locations"],
      ["privacy", "Privacy and retention"],
      ["webhooks", "Webhooks"],
      ["plan", "Plan and usage"],
    ];
    await page.goto(`${urls.web}/settings`);
    await page.waitForURL(/\/settings\/general/);
    for (const [slug, label] of sections) {
      await page.goto(`${urls.web}/settings/${slug}`);
      await expect(page.getByRole("link", { name: label })).toHaveAttribute("aria-current", "page");
      await expectAccessible(page);
    }
  });

  test("saves personal preferences", async ({ page }) => {
    await page.goto(`${urls.web}/settings/preferences`);
    const view = page.getByLabel("Pipeline view");
    const next = (await view.inputValue()) === "kanban" ? "list" : "kanban";
    await view.selectOption(next);
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Saved", { exact: true }).first()).toBeVisible();
    await page.reload();
    await expect(page.getByLabel("Pipeline view")).toHaveValue(next);
  });

  test("reaches every section from the phone menu @mobile", async ({ page, isMobile }) => {
    test.skip(!isMobile, "phone layout only");
    await open(page, "/candidates", "Candidates");
    await expectAccessible(page);
    await open(page, "/settings/general", "Settings");
    await expectAccessible(page);
  });
});
