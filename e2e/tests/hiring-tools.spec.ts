import { expect, test, type Page } from "@playwright/test";
import { expectAccessible, signInToKadr, site, unique, urls } from "./support";

async function jobId(page: Page, title = "Senior Python Backend Engineer"): Promise<string> {
  await page.goto(`${urls.web}/jobs`);
  await page.getByText(title).first().click();
  await page.waitForURL(/\/jobs\/job_[0-9A-Z]+/);
  return page.url().match(/jobs\/(job_[0-9A-Z]+)/)?.[1] as string;
}

test.describe("hiring tools", () => {
  test.beforeEach(async ({ page }) => {
    await signInToKadr(page);
  });

  test("adds a question to the application form and applicants see it", async ({ page }) => {
    const id = await jobId(page);
    const question = `Can you start within a month? ${unique("q").split(".")[1]}`;
    await page.goto(`${urls.web}/jobs/${id}/form`);
    await expect(page.getByRole("link", { name: "Form" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { name: "What applicants see" })).toBeVisible();
    await expectAccessible(page);
    await page.getByRole("button", { name: "Yes / no" }).click();
    await page.getByRole("textbox", { name: "Question in English" }).last().fill(question);
    await page.getByRole("textbox", { name: "Question in Persian" }).last().fill("می‌توانید ظرف یک ماه شروع کنید؟");
    await expect(page.getByLabel("What applicants see").getByText(question)).toBeVisible();
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Application form saved").first()).toBeVisible();

    await page.goto(`${urls.careers}/c/${site}`);
    await page.getByText("Senior Python Backend Engineer").first().click();
    await page.waitForURL(new RegExp(`/c/${site}/jobs/[^/?]+`));
    const apply = `${page.url().split("?")[0]}/apply`;
    await expect(async () => {
      await page.goto(apply);
      await expect(page.getByText(question)).toBeVisible({ timeout: 5_000 });
    }).toPass({ timeout: 120_000 });

    await page.goto(`${urls.web}/jobs/${id}/form`);
    const card = page.locator("fieldset").filter({ has: page.locator(`input[value="${question}"]`) });
    await card.getByRole("button", { name: "Remove question" }).click();
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Application form saved").first()).toBeVisible();
  });

  test("shares a referral link and refers a friend", async ({ page }) => {
    const id = await jobId(page);
    const friend = `Referred ${unique("friend").split(".")[1]}`;
    await page.goto(`${urls.web}/jobs/${id}/publish`);
    await expect(page.getByRole("heading", { name: "Employee referrals" })).toBeVisible();
    await page.getByRole("button", { name: "Referral link" }).click();
    let dialog = page.getByRole("dialog");
    await dialog.getByLabel("Teammate").selectOption({ index: 1 });
    await dialog.getByRole("button", { name: "Create link" }).click();
    await expect(dialog.getByText(`/c/${site}/jobs/`)).toBeVisible();
    await dialog.getByRole("button", { name: "Close", exact: true }).first().click();

    await page.getByRole("button", { name: "Refer someone" }).click();
    dialog = page.getByRole("dialog");
    await dialog.getByLabel("Teammate").selectOption({ index: 1 });
    await dialog.getByLabel("Full name").fill(friend);
    await dialog.getByLabel("Email").fill(`${unique("friend")}@example.com`);
    await dialog.getByLabel("How they know each other").fill("Former colleague");
    await dialog.getByRole("button", { name: "Add referral" }).click();
    const confirmation = page.getByRole("status").filter({ hasText: friend });
    await expect(confirmation).toBeVisible();
    await expect(confirmation.getByRole("paragraph")).toHaveText(`${friend} was added to the candidates`);
    const referral = page.getByRole("link", { name: friend, exact: true });
    await expect(referral).toBeVisible();
    await expect(referral).toHaveAttribute("href", new RegExp(`/jobs/${id}/pipeline\\?app=[A-Za-z0-9_]+$`));
    const target = await referral.getAttribute("href");
    await page.reload();
    await expect(referral).toHaveAttribute("href", target as string);
    await expect(referral).toBeVisible();
    await expect(page.getByRole("heading", { name: "Personal links" })).toBeVisible();
    await expectAccessible(page);
  });

  test("tags, follows and annotates an application from the side panel", async ({ page }) => {
    const id = await jobId(page);
    const tag = unique("tag").split(".")[1] as string;
    const note = `Strong systems thinking ${tag}`;
    await page.goto(`${urls.web}/jobs/${id}/pipeline`);
    await page.getByRole("radio", { name: "List" }).click();
    await page.locator("tbody tr button.font-semibold").first().click();
    const panel = page.getByRole("dialog");
    await expect(panel.getByRole("tab", { name: "Summary" })).toBeVisible();

    await panel.getByRole("button", { name: "Tag", exact: true }).click();
    await panel.getByRole("textbox", { name: "New tag" }).fill(tag);
    await panel.getByRole("textbox", { name: "New tag" }).press("Enter");
    await expect(panel.getByText(tag, { exact: true })).toBeVisible();

    await panel.getByRole("button", { name: "More actions" }).click();
    const follow = page.getByRole("menuitem", { name: /^(Follow|Stop following)$/ });
    const wasFollowing = (await follow.textContent())?.includes("Stop") ?? false;
    await follow.click();
    await expect(page.getByText(wasFollowing ? "You no longer follow this application" : "You will be notified about this application").first()).toBeVisible();

    await panel.getByRole("tab", { name: /Notes/ }).click();
    await panel.getByLabel("New note").fill(note);
    await panel.getByRole("button", { name: "Post" }).click();
    const item = panel.locator("li").filter({ hasText: note });
    await expect(item).toBeVisible();
    await item.getByRole("button", { name: "Note actions" }).click();
    await page.getByRole("menuitem", { name: "Edit" }).click();
    await item.getByRole("textbox", { name: "Edit note" }).fill(`${note} and clear writing`);
    await item.getByRole("button", { name: "Save" }).click();
    await expect(panel.getByText(`${note} and clear writing`)).toBeVisible();
    await expect(panel.locator("li").filter({ hasText: `${note} and clear writing` }).getByText("edited")).toBeVisible();
    const edited = panel.locator("li").filter({ hasText: `${note} and clear writing` });
    await edited.getByRole("button", { name: "Note actions" }).click();
    await page.getByRole("menuitem", { name: "Delete" }).click();
    await edited.getByRole("button", { name: "Delete" }).click();
    await expect(panel.getByText(`${note} and clear writing`)).toBeHidden();

    await panel.getByRole("tab", { name: "Summary" }).click();
    await panel.getByRole("button", { name: `Remove tag ${tag}` }).click();
    await expect(panel.getByText(tag, { exact: true })).toBeHidden();
  });

  test("shows what happened on a job and what waits for approval", async ({ page }) => {
    const id = await jobId(page);
    await page.goto(`${urls.web}/jobs/${id}/activity`);
    await expect(page.getByRole("heading", { name: "Job activity" })).toBeVisible();
    const feed = page.locator("ol > li");
    await expect(feed.first()).toBeVisible();
    await expect(page.getByText(/^(application|job|consent)[ .](created|screened|parsed|recorded|published)$/)).toHaveCount(0);
    await expectAccessible(page);

    await page.goto(`${urls.web}/approvals`);
    const sections = page.getByRole("navigation", { name: "Approval sections" });
    await expect(sections.getByRole("link")).toHaveCount(3);
    await expect(page.getByRole("heading", { name: "Candidate review requests" })).toBeVisible();
    await expectAccessible(page);
  });

  test("writes an interview kit for a stage of the job", async ({ page }) => {
    const id = await jobId(page);
    const example = unique("kit").split(".")[1];
    const question = `Describe a migration you led ${example}`;
    const attribute = `Ownership ${example}`;
    await page.goto(`${urls.web}/jobs/${id}/kits`);
    await expect(page.getByRole("link", { name: "Interview guides" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { name: "Interview guides" })).toBeVisible();
    await expectAccessible(page);
    const editGuide = page.getByRole("button", { name: /^(Edit the guide for .+|Create guide)$/ }).first();
    await editGuide.click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Default length").selectOption("45");
    await dialog.getByRole("button", { name: "Add question" }).click();
    await dialog.getByRole("textbox", { name: /^Questions \d+$/ }).last().fill(question);
    await dialog.getByRole("button", { name: "Add attribute" }).click();
    await dialog.getByRole("textbox", { name: /^Scorecard attributes \d+$/ }).last().fill(attribute);
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Interview guide saved").first()).toBeVisible();
    await expect(page.getByText(question)).toBeVisible();
    await expect(page.getByText("45 minutes").first()).toBeVisible();
    await page.reload();
    await expect(page.getByText(question, { exact: true })).toBeVisible();
    await expect(page.getByText(attribute, { exact: true })).toBeVisible();
    await editGuide.click();
    await expect(dialog.getByLabel("Default length")).toHaveValue("45");
    await expect(dialog.getByRole("textbox", { name: /^Questions \d+$/ }).last()).toHaveValue(question);
    await expect(dialog.getByRole("textbox", { name: /^Scorecard attributes \d+$/ }).last()).toHaveValue(attribute);
  });

  test("adds and removes a stage automation rule", async ({ page }) => {
    await page.goto(`${urls.web}/settings/automation`);
    await expect(page.getByRole("heading", { name: "Stage automation" })).toBeVisible();
    const before = await page.getByRole("button", { name: "Delete rule" }).count();
    await page.getByRole("button", { name: "New rule" }).click();
    const dialog = page.getByRole("dialog");
    const name = `Tell the team ${unique("rule").split(".")[1]}`;
    const created = page.getByRole("listitem").filter({ has: page.getByText(name, { exact: true }) });
    await dialog.getByLabel("Name").fill(name);
    await dialog.getByLabel("Stage", { exact: true }).selectOption({ index: 1 });
    await dialog.getByRole("combobox", { name: "Action", exact: true }).selectOption("notify_team");
    const note = "Check the applicant’s availability.\nOffer two interview times.";
    const message = dialog.getByRole("textbox", { name: "What to tell them" });
    await message.fill(note);
    await expect(message).toHaveValue(note);
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Try on past applications" }).click();
    await expect(dialog.getByText(/this rule would have run/)).toBeVisible();
    await dialog.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Rule saved").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Delete rule" })).toHaveCount(before + 1);
    await expectAccessible(page);
    await page.reload();
    await expect(created.getByText("Tell the team", { exact: true })).toBeVisible();
    await created.getByRole("button", { name: "Edit rule" }).click();
    await expect(message).toHaveValue(note);
    await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
    await created.getByRole("button", { name: "Delete rule" }).click();
    await created.getByRole("button", { name: "Delete it" }).click();
    await expect(created).toHaveCount(0);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Stage automation" })).toBeVisible();
    await expect(created).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Delete rule" })).toHaveCount(before);

    await page.goto(`${urls.web}/settings/pipelines`);
    await expect(page.getByRole("button", { name: "Stage details" }).first()).toBeVisible();
    await page.getByRole("button", { name: "Stage details" }).nth(3).click();
    await expect(page.getByRole("switch", { name: "Anonymous review" }).first()).toBeVisible();
    await expectAccessible(page);

    await page.goto(`${urls.web}/settings/plan`);
    await expect(page.getByRole("heading", { name: "This month" })).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "AI screenings" })).toBeVisible();
  });
});
