import { JOB, expect, test } from "./harness";

test("applicants on a board are read and handed back as the task result", async ({ rig }) => {
  await rig.pair();
  await rig.signIn("jobinja.ir");
  await rig.set({ assist: { classify: { pick: "برنامه‌نویسی" } } });
  const post = await rig.queue({ provider: "jobinja", kind: "publish_job", title: "Post", payload: { job: JOB, url: "https://jobinja.ir/manage/jobs/create" } });
  await rig.poll();
  const posted = await rig.result(post.id);
  expect(posted).toMatchObject({ outcome: "done" });
  expect(posted.result).toMatchObject({
    url: "https://jobinja.ir/companies/fixture/jobs/jo001",
    manage_url: "https://jobinja.ir/manage/jobs/jo001?created=1",
    applicants_url: "https://jobinja.ir/manage/jobs/jo001/applicants",
  });

  const sync = await rig.queue({
    provider: "jobinja",
    kind: "sync_applicants",
    ref: "pub_1",
    title: "Read applicants on Jobinja",
    payload: { url: "https://jobinja.ir/manage/jobs/jo001/applicants" },
  });
  await rig.poll();
  const done = await rig.result(sync.id);
  expect(done).toMatchObject({ outcome: "done" });
  const people = (done.result as { applicants: Record<string, string>[] }).applicants;
  expect(people.map((person) => person.name)).toEqual(["پریسا مرادی", "کامران فرهادی", "شیرین احمدی"]);
  expect(people[0]).toMatchObject({
    email: "parisa.moradi@fixture.test",
    phone: "09121112233",
    resume_url: "https://jobinja.ir/manage/resumes/101/download",
    external_id: "ap-101",
    resume_name: "resume-101.pdf",
    resume_type: "application/pdf",
  });
  const after = await rig.state();
  expect(after.downloads).toEqual(["101", "102", "103"]);
  expect(after.files).toHaveLength(3);
  expect(after.files[0]).toMatchObject({ product: "kadr", name: "resume-101.pdf", content_type: "application/pdf", type: "application/pdf", head: "%PDF-1.4" });
  expect(after.files[0].received).toBe(after.files[0].size);
  expect(people.map((person) => person.resume_file_id)).toEqual(after.files.map((item: { id: string }) => item.id));
  expect(after.learned).not.toContainEqual(expect.objectContaining({ page: "applicants" }));
});

test("a job is closed on the board, confirmation dialog included", async ({ rig }) => {
  await rig.pair();
  await rig.signIn("jobinja.ir");
  await rig.set({ assist: { classify: { pick: "برنامه‌نویسی" } } });
  const post = await rig.queue({ provider: "jobinja", kind: "publish_job", title: "Post", payload: { job: JOB, url: "https://jobinja.ir/manage/jobs/create" } });
  await rig.poll();
  expect(await rig.result(post.id)).toMatchObject({ outcome: "done" });
  const close = await rig.queue({ provider: "jobinja", kind: "remove_job", title: "Close on Jobinja", payload: { url: "https://jobinja.ir/manage/jobs/jo001" } });
  await rig.poll();
  expect(await rig.result(close.id)).toMatchObject({ outcome: "done" });
  expect((await rig.state()).posts[0].closed).toBe(true);
});

test("a profile page gets the panel: AI read, then one click into a Kadr job or an Ahanroba pool", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    tools: {
      "kadr.list_open_roles": { items: [{ id: "job_1", title: "Senior Backend Engineer", city: "Tehran" }, { id: "job_2", title: "Product Designer", city: "Shiraz" }] },
      "kadr.import_candidate": { candidate_id: "cand_1", created: true, url: "https://kadr.resana.test/candidates/cand_1" },
      "ahanroba.list_pools": { pools: [{ id: "pool_1", name: "Backend engineers" }] },
      "ahanroba.import_talent": { talent_id: "tal_1", created: false },
    },
    assist: {
      summarize: { headline: "Senior backend engineer, eight years, payments and ads", points: [{ text: "Strong Python and PostgreSQL", tone: "good" }, { text: "No people-management history shown", tone: "neutral" }] },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://www.linkedin.com/in/parisa-moradi/");
  const overlay = page.locator("[data-resana-overlay]");
  await expect(overlay.getByRole("button", { name: "Open Resana" })).toBeVisible();
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "Parisa Moradi" })).toBeVisible();
  await expect(overlay.getByText("Senior Backend Engineer at Tapsell")).toBeVisible();
  await expect(overlay.getByText("PostgreSQL")).toBeVisible();

  await overlay.getByRole("button", { name: "Read this profile" }).click();
  await expect(overlay.getByText("Senior backend engineer, eight years, payments and ads")).toBeVisible();
  await expect(overlay.getByText("Strong Python and PostgreSQL")).toBeVisible();

  await expect(overlay.getByText("Senior Backend Engineer", { exact: true })).toBeVisible();
  await overlay.locator(".rs-item", { hasText: "Senior Backend Engineer" }).getByRole("button", { name: "Add" }).click();
  await expect(overlay.getByRole("status")).toContainText("Added");
  let calls = (await rig.state()).calls;
  const imported = calls.find((call: any) => call.tool === "kadr.import_candidate");
  expect(imported.arguments).toMatchObject({
    job_id: "job_1",
    source: { provider: "linkedin", url: "https://www.linkedin.com/in/parisa-moradi/" },
    profile: { name: "Parisa Moradi", location: "Tehran, Tehran Province, Iran", skills: ["Python", "PostgreSQL", "Kubernetes"] },
  });
  expect(imported.arguments.profile.experience[0]).toMatchObject({ title: "Senior Backend Engineer", company: "Tapsell" });

  await overlay.getByRole("button", { name: "Ahanroba" }).click();
  await overlay.locator(".rs-item", { hasText: "Backend engineers" }).getByRole("button", { name: "Add" }).click();
  await expect(overlay.getByRole("status")).toContainText("Already there");
  calls = (await rig.state()).calls;
  expect(calls.find((call: any) => call.tool === "ahanroba.import_talent").arguments).toMatchObject({ pool_id: "pool_1", profile: { name: "Parisa Moradi" } });

  await overlay.getByRole("button", { name: "Draft a message" }).click();
  await expect(overlay.getByText("AI is not available right now")).toBeVisible();
  await rig.set({ assist: { draft: { draft: "Hi Parisa, we are hiring a senior backend engineer at DigiNow and your work on payments stood out." } } });
  await overlay.getByRole("button", { name: "Try again" }).click();
  await overlay.getByRole("button", { name: "Put it in the box" }).click();
  await expect(page.locator(".msg-form__contenteditable")).toContainText("Hi Parisa, we are hiring");
});

test("a GitHub profile is captured with languages from its repositories", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    tools: { "kadr.list_open_roles": { items: [{ id: "job_9", title: "Platform Engineer" }] }, "kadr.import_candidate": { candidate_id: "cand_2", created: true } },
  });
  const page = await rig.context.newPage();
  await page.goto("https://github.com/amirnouri");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "Amir Nouri" })).toBeVisible();
  await overlay.locator(".rs-item", { hasText: "Platform Engineer" }).getByRole("button", { name: "Add" }).click();
  await expect(overlay.getByRole("status")).toContainText("Added");
  const call = (await rig.state()).calls.find((item: any) => item.tool === "kadr.import_candidate");
  expect(call.arguments.profile).toMatchObject({ name: "Amir Nouri", skills: ["Go", "Rust"], emails: ["amir.nouri@fixture.test"] });
  expect(call.arguments.source).toEqual({ provider: "github", url: "https://github.com/amirnouri" });

  await page.goto("https://github.com/amirnouri/tracekit");
  await expect(page.locator("[data-resana-overlay]").getByRole("button", { name: "Open Resana" })).toBeVisible();
  await page.locator("[data-resana-overlay]").getByRole("button", { name: "Open Resana" }).click();
  await expect(page.locator("[data-resana-overlay]").getByRole("heading", { name: "Amir Nouri" })).toHaveCount(0);
});

test("applicants seen on a board are imported into a Kadr job from the panel", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    tools: { "kadr.list_open_roles": { items: [{ id: "job_1", title: "Senior Backend Engineer" }] }, "kadr.import_applicants": { created: 2, updated: 0 } },
  });
  const page = await rig.context.newPage();
  await page.goto("https://jobvision.ir/employer/jobs/jo001/candidates");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "2 applicants on this page" })).toBeVisible();
  await overlay.getByRole("button", { name: "Import" }).click();
  await expect(overlay.getByRole("status")).toContainText("2 added, 0 already there");
  const call = (await rig.state()).calls.find((item: any) => item.tool === "kadr.import_applicants");
  expect(call.arguments).toMatchObject({ job_id: "job_1", provider: "jobvision" });
  expect(call.arguments.applicants.map((person: any) => person.name)).toEqual(["امید کرمی", "ندا شفیعی"]);
});

test("a role is posted from the panel: the product queues it and the same tab does it", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    job: { ...JOB, title: "Senior Backend Developer" },
    tools: { "kadr.list_open_roles": { items: [{ id: "job_1", title: "Senior Backend Developer", city: "Tehran" }] }, "kadr.publish_job": { publications: [{ publication_id: "pub_job_1", channel: "quera", status: "queued" }] } },
  });
  const page = await rig.context.newPage();
  await page.goto("https://quera.org/magnet/company/jobs/new");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "Post a job here" })).toBeVisible();
  await overlay.locator(".rs-item", { hasText: "Senior Backend Developer" }).getByRole("button", { name: "Post" }).click();
  await expect(page).toHaveURL(/\/magnet\/jobs\/qu001/, { timeout: 30_000 });
  await expect(page.locator("[data-resana-overlay]").getByRole("status")).toContainText("Posted");
  const store = await rig.state();
  expect(store.calls.find((call: any) => call.tool === "kadr.publish_job").arguments).toEqual({ job_id: "job_1", channels: [{ channel: "quera", mode: "companion" }] });
  expect(store.posts[0].fields.title).toBe("Senior Backend Developer");
  expect(store.results.at(-1)).toMatchObject({ outcome: "done" });
  expect(store.learned).toContainEqual({ provider: "quera", page: "post_job", url: "https://quera.org/magnet/company/jobs/new" });
});

test("a Fori opening is posted from the panel: post_opening queues it and the same tab does it", async ({ rig }) => {
  await rig.set({
    products: [{ id: "fori", name: "Fori", name_fa: "فوری", app_url: "https://fori.resana.test", tools: ["import_applicant", "list_branch_openings", "list_branches", "post_opening"] }],
  });
  await rig.pair();
  await rig.set({
    job: { ...JOB, title: "Cashier" },
    tools: {
      "fori.list_branch_openings": { items: [{ id: "opn_1", title: "Cashier", branch: { id: "br_1", name: "Sadeghieh" } }] },
      "fori.post_opening": { status: "published", publications: [{ publication_id: "pub_opn_1", opening_id: "opn_1", channel: "board:quera", mode: "companion", status: "publishing" }] },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://quera.org/magnet/company/jobs/new");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "Post a job here" })).toBeVisible();
  const row = overlay.locator(".rs-item", { hasText: "Cashier" });
  await expect(row).toContainText("Sadeghieh");
  await row.getByRole("button", { name: "Post" }).click();
  await expect(page).toHaveURL(/\/magnet\/jobs\/qu001/, { timeout: 30_000 });
  await expect(page.locator("[data-resana-overlay]").getByRole("status")).toContainText("Posted");
  const store = await rig.state();
  expect(store.calls.find((call: any) => call.tool === "fori.post_opening").arguments).toEqual({ opening_id: "opn_1", channels: [{ channel: "quera", mode: "companion" }] });
  expect(store.posts[0].fields.title).toBe("Cashier");
  expect(store.results.at(-1)).toMatchObject({ outcome: "done" });
});

test("a Niroo ad waits for the owner's approval and the panel says so instead of failing", async ({ rig }) => {
  await rig.set({
    products: [{ id: "niroo", name: "Niroo", name_fa: "نیرو", app_url: "https://niroo.resana.test", tools: ["get_hire", "list_hires", "publish_ad"] }],
  });
  await rig.pair();
  await rig.set({
    tools: {
      "niroo.list_hires": { items: [{ id: "hir_1", title: "Barista" }] },
      "niroo.publish_ad": { status: "pending_approval", approval_id: "apr_1", hire_id: "hir_1", channels: [{ channel: "quera", mode: "companion" }] },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://quera.org/magnet/company/jobs/new");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await overlay.locator(".rs-item", { hasText: "Barista" }).getByRole("button", { name: "Post" }).click();
  await expect(overlay.getByRole("status")).toContainText("Sent for approval");
  await expect(overlay.getByRole("status")).toContainText("Niroo");
  const store = await rig.state();
  expect(store.calls.find((call: any) => call.tool === "niroo.publish_ad").arguments).toEqual({ hire_id: "hir_1", channels: [{ channel: "quera", mode: "companion" }] });
  expect(store.tasks).toEqual([]);
  expect(store.posts).toEqual([]);
});

const KADR = { id: "kadr", name: "Kadr", name_fa: "کادر", app_url: "https://kadr.resana.test", tools: ["get_job", "import_applicants", "import_candidate", "list_open_roles", "publish_job"] };
const FORI = { id: "fori", name: "Fori", name_fa: "فوری", app_url: "https://fori.resana.test", tools: ["import_applicant", "list_branch_openings", "list_branches", "post_opening"] };
const MOAREF = { id: "moaref", name: "Moaref", name_fa: "معرف", app_url: "https://moaref.resana.test", tools: ["get_share_link", "list_my_share_links", "list_referable_jobs", "refer_candidate"] };

test("a board's applicants go to a Fori opening from its own tab; people without a mobile are counted, not sent", async ({ rig }) => {
  await rig.set({ products: [KADR, FORI] });
  await rig.pair();
  await rig.set({
    tools: {
      "kadr.list_open_roles": { items: [{ id: "job_1", title: "Senior Backend Engineer" }] },
      "fori.list_branch_openings": { items: [{ id: "opn_1", title: "Cashier", branch: { id: "br_1", name: "Sadeghieh" } }] },
      "fori.import_applicant": { application_id: "app_1", created: true },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://jobvision.ir/employer/jobs/jo001/candidates");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "2 applicants on this page" })).toBeVisible();
  await overlay.getByRole("button", { name: "Fori" }).click();
  const row = overlay.locator(".rs-item", { hasText: "Cashier" });
  await expect(row).toContainText("Sadeghieh");
  await row.getByRole("button", { name: "Import" }).click();
  await expect(overlay.getByRole("status")).toContainText("1 added, 0 already there, 1 left out");
  const calls = (await rig.state()).calls.filter((call: any) => call.tool === "fori.import_applicant");
  expect(calls).toHaveLength(1);
  expect(calls[0].arguments).toMatchObject({ opening_id: "opn_1", applicant: { name: "امید کرمی" }, source: { provider: "jobvision" } });
  expect((await rig.state()).calls.some((call: any) => call.tool === "kadr.import_applicants")).toBe(false);
});

test("a profile page offers the products that take a person, and a Moaref referral goes with the profile link", async ({ rig }) => {
  await rig.set({ products: [KADR, FORI, MOAREF] });
  await rig.pair();
  await rig.set({
    tools: {
      "kadr.list_open_roles": { items: [{ id: "job_1", title: "Senior Backend Engineer" }] },
      "moaref.list_referable_jobs": { items: [{ id: "mjob_1", title: "Backend Engineer" }] },
      "moaref.refer_candidate": { referral_id: "ref_1", created: true },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://www.linkedin.com/in/parisa-moradi/");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "Parisa Moradi" })).toBeVisible();
  await expect(overlay.getByRole("button", { name: "Moaref" })).toBeVisible();
  await expect(overlay.getByRole("button", { name: "Fori" })).toHaveCount(0);
  await overlay.getByRole("button", { name: "Moaref" }).click();
  await overlay.locator(".rs-item", { hasText: "Backend Engineer" }).getByRole("button", { name: "Refer" }).click();
  await expect(overlay.getByRole("status")).toContainText("Added");
  const referral = (await rig.state()).calls.find((call: any) => call.tool === "moaref.refer_candidate");
  expect(referral.arguments).toMatchObject({ job_id: "mjob_1", name: "Parisa Moradi", profile_url: "https://www.linkedin.com/in/parisa-moradi/" });
});

test("a Moaref referral without a mobile hands back the referrer's link instead of claiming it was added", async ({ rig }) => {
  await rig.set({ products: [MOAREF] });
  await rig.pair();
  await rig.set({
    tools: {
      "moaref.list_referable_jobs": { items: [{ id: "mjob_1", title: "Backend Engineer" }] },
      "moaref.refer_candidate": { status: "link_to_send", reason: "no_phone", url: "https://moaref.resana.test/r/ab12", short_code: "ab12" },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://www.linkedin.com/in/parisa-moradi/");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await overlay.locator(".rs-item", { hasText: "Backend Engineer" }).getByRole("button", { name: "Refer" }).click();
  await expect(overlay.getByRole("status")).toContainText("No mobile on this page");
  await expect(overlay.getByRole("status").getByRole("link")).toHaveAttribute("href", "https://moaref.resana.test/r/ab12");
});

test("an import a person must finish in the product points there instead of reporting a failure", async ({ rig }) => {
  await rig.set({ products: [FORI] });
  await rig.pair();
  await rig.set({
    tools: {
      "fori.list_branch_openings": { items: [{ id: "opn_1", title: "Cashier", branch: { id: "br_1", name: "Sadeghieh" } }] },
      "fori.import_applicant": { status: "requires_human", confirm_url: "https://fori.resana.test/applications/app_1" },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://jobvision.ir/employer/jobs/jo001/candidates");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await overlay.locator(".rs-item", { hasText: "Cashier" }).getByRole("button", { name: "Import" }).click();
  await expect(overlay.getByRole("status")).toContainText("Fori needs a person to finish this");
  await expect(overlay.getByRole("status").getByRole("link")).toHaveAttribute("href", "https://fori.resana.test/applications/app_1");
});

test("a product that refuses says why in its own words", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    tools: {
      "kadr.list_open_roles": { items: [{ id: "job_1", title: "Senior Backend Engineer" }] },
      "ahanroba.list_pools": { status: "error", text: "Error executing tool list_pools: forbidden: No Ahanroba workspace is linked to this company" },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://www.linkedin.com/in/parisa-moradi/");
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.getByRole("button", { name: "Open Resana" }).click();
  await expect(overlay.getByRole("heading", { name: "Parisa Moradi" })).toBeVisible();
  await overlay.getByRole("button", { name: "Ahanroba" }).click();
  await expect(overlay.getByText("No Ahanroba workspace is linked to this company")).toBeVisible();
  await expect(overlay.getByText("Resana answered")).toHaveCount(0);
  await expect(overlay.getByText("Error executing tool")).toHaveCount(0);
});
