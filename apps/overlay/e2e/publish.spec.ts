import { JOB, expect, test } from "./harness";

test("a queued job is posted on a classic board once the person is signed in there", async ({ rig }) => {
  await rig.pair();
  await rig.set({ assist: { classify: { pick: "برنامه‌نویسی" } } });
  const task = await rig.queue({ provider: "jobinja", kind: "publish_job", title: "Post “Backend” on Jobinja", payload: { job: JOB } });

  await rig.poll();
  const first = await rig.result(task.id);
  expect(first).toMatchObject({ outcome: "attention", error_code: "sign_in_required" });
  expect((await rig.state()).posts).toHaveLength(0);

  await rig.poll();
  expect((await rig.state()).results).toHaveLength(1);

  await rig.signIn("jobinja.ir");
  const visit = await rig.context.newPage();
  await visit.goto("https://jobinja.ir/manage/jobs");
  await expect.poll(async () => (await rig.state()).results.filter((item: any) => item.id === task.id).length, { timeout: 45_000 }).toBe(2);
  const done = (await rig.state()).results.at(-1);
  expect(done).toMatchObject({ outcome: "done" });
  expect(done.result.url).toMatch(/^https:\/\/jobinja\.ir\/companies\/fixture\/jobs\/jo001$/);
  expect(done.result.filled).toEqual(expect.arrayContaining(["title", "description", "category", "city", "employment_type", "salary_min", "apply_url"]));

  const store = await rig.state();
  expect(store.posts).toHaveLength(1);
  expect(store.posts[0].fields).toMatchObject({
    title: JOB.title,
    category: "1",
    province: "thr",
    type: "full",
    experience: "3",
    salary: "60",
    apply_url: JOB.apply_url,
    skills: "Python، FastAPI، PostgreSQL",
  });
  expect(store.posts[0].fields.description).toContain("• طراحی سرویس با FastAPI");
  expect(store.learned).toContainEqual({ provider: "jobinja", page: "post_job", url: "https://jobinja.ir/manage/jobs/create" });
  expect(store.assists.some((call: any) => call.task === "classify" && call.surface === "overlay.category")).toBe(true);
  await expect.poll(() => rig.context.pages().filter((page) => page.url().includes("jobinja.ir")).map((page) => page.url())).toEqual(["https://jobinja.ir/manage/jobs"]);
});

test("a script-driven board with custom dropdowns and a rich editor is filled and confirmed by its toast", async ({ rig }) => {
  await rig.pair();
  await rig.set({ assist: { classify: { pick: "نرم‌افزار" } } });
  const task = await rig.queue({
    provider: "jobvision",
    kind: "publish_job",
    title: "Post “Backend” on JobVision",
    payload: { job: JOB, url: "https://jobvision.ir/employer/jobs/new" },
  });
  await rig.poll();
  const done = await rig.result(task.id);
  expect(done).toMatchObject({ outcome: "done" });
  expect((done.result as { url: string }).url).toBe("https://jobvision.ir/employer/jobs/jo001");
  const post = (await rig.state()).posts[0].fields;
  expect(post).toMatchObject({
    title: JOB.title,
    category: "it",
    city: "تهران",
    contract: "FULL",
    workplace: "HYBRID",
    salary_min: "60000000",
    salary_max: "90000000",
    apply_url: JOB.apply_url,
  });
  expect(post.description_html).toContain("<li>");
  expect(post.description).toContain("طراحی سرویس با FastAPI");
});

test("an English board with placeholders, a tag box and a redirect is posted too", async ({ rig }) => {
  await rig.pair();
  const task = await rig.queue({
    provider: "quera",
    kind: "publish_job",
    title: "Post “Backend” on Quera",
    payload: { job: { ...JOB, title: "Senior Backend Developer" }, url: "https://quera.org/magnet/company/jobs/new" },
  });
  await rig.poll();
  const done = await rig.result(task.id);
  expect(done).toMatchObject({ outcome: "done" });
  expect((done.result as { url: string }).url).toContain("https://quera.org/magnet/jobs/qu001");
  expect((await rig.state()).posts[0].fields).toMatchObject({
    title: "Senior Backend Developer",
    city: "تهران",
    cooperation: "ft",
    workplace: "hybrid",
    level: "senior",
    salary_min: "60000000",
    salary_max: "90000000",
    skills: ["Python", "FastAPI", "PostgreSQL"],
    apply_url: JOB.apply_url,
  });
});

test("a marketplace wizard is walked through: category, details, confirm", async ({ rig }) => {
  await rig.pair();
  const task = await rig.queue({
    provider: "divar",
    kind: "publish_job",
    title: "Post “Backend” on Divar",
    payload: { job: { ...JOB, remote_type: "remote" }, url: "https://divar.ir/new" },
  });
  await rig.poll();
  const done = await rig.result(task.id);
  expect(done).toMatchObject({ outcome: "done" });
  expect((done.result as { url: string }).url).toBe("https://divar.ir/v/di001");
  expect((await rig.state()).posts[0].fields).toMatchObject({
    category: "jobs",
    title: JOB.title,
    city: "تهران",
    contract: "full",
    remote: true,
    salary: "60000000",
  });
});

test("a form it cannot finish waits for the person, and their own submit is recorded without a click in Resana", async ({ rig }) => {
  await rig.pair();
  await rig.signIn("jobinja.ir");
  await rig.set({ assist: { classify: { source: "rules" } } });
  const task = await rig.queue({
    provider: "jobinja",
    kind: "publish_job",
    title: "Post “Backend” on Jobinja",
    payload: { job: JOB, url: "https://jobinja.ir/manage/jobs/create" },
  });
  await rig.poll();
  const asked = await rig.result(task.id);
  expect(asked).toMatchObject({ outcome: "attention", error_code: "review_required" });
  expect(String(asked.error)).toContain("دسته‌بندی شغلی");
  expect((await rig.state()).posts).toHaveLength(0);

  const page = rig.context.pages().find((item) => item.url().includes("/manage/jobs/create"));
  expect(page).toBeTruthy();
  if (!page) return;
  await expect(page.locator("#jtitle")).toHaveValue(JOB.title);
  await page.selectOption("#jcat", "1");
  await page.click("button[type=submit]");
  await expect.poll(async () => (await rig.state()).results.at(-1)?.outcome, { timeout: 30_000 }).toBe("done");
  const done = (await rig.state()).results.at(-1);
  expect(done.result).toMatchObject({ by: "person", url: "https://jobinja.ir/companies/fixture/jobs/jo001" });
  expect((await rig.state()).posts).toHaveLength(1);
});

test("with publishing switched off the form is filled and left for the person", async ({ rig }) => {
  await rig.pair();
  await rig.options.reload();
  await rig.options.uncheck("#auto-submit");
  const task = await rig.queue({
    provider: "quera",
    kind: "publish_job",
    title: "Post “Backend” on Quera",
    payload: { job: JOB, url: "https://quera.org/magnet/company/jobs/new" },
  });
  await rig.poll();
  const asked = await rig.result(task.id);
  expect(asked).toMatchObject({ outcome: "attention", error_code: "review_required" });
  expect((await rig.state()).posts).toHaveLength(0);
  const page = rig.context.pages().find((item) => item.url().includes("/magnet/company/jobs/new"));
  await expect(page!.locator("input[name=position]")).toHaveValue(JOB.title);
});
