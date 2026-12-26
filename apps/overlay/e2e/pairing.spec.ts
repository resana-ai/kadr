import { expect, test } from "./harness";

test("a Resana page asks to pair, and nothing is paired until the person confirms in the extension", async ({ rig }) => {
  const page = await rig.context.newPage();
  await page.goto(`https://app.resana.test/settings/companion?core=${encodeURIComponent(rig.server.coreUrl)}&code=123-456-789`);
  await expect(page.locator("#seen")).toContainText("not paired");
  await page.click("#pair");
  await expect(rig.options.getByRole("heading", { name: "Connect this browser?" })).toBeVisible();
  await expect(rig.options.getByText("https://app.resana.test")).toBeVisible();
  await expect(rig.options.getByText(rig.server.coreUrl).first()).toBeVisible();
  expect((await rig.state()).pairings).toHaveLength(0);
  await rig.options.getByRole("button", { name: "Connect", exact: true }).first().click();
  await expect(rig.options.getByRole("heading", { name: "This browser is connected" })).toBeVisible();
  await expect(rig.options.getByText("DigiNow")).toBeVisible();
  expect((await rig.state()).pairings).toHaveLength(1);
  expect((await rig.state()).pairings[0].browser).toBe("Chrome");
});

test("a pairing request can be declined, a wrong code is refused, and unpairing forgets the key", async ({ rig }) => {
  const page = await rig.context.newPage();
  await page.goto(`https://app.resana.test/settings/companion?core=${encodeURIComponent(rig.server.coreUrl)}&code=000-000-000`);
  await page.click("#pair");
  await expect(rig.options.getByRole("heading", { name: "Connect this browser?" })).toBeVisible();
  await rig.options.getByRole("button", { name: "Not now" }).click();
  await expect(rig.options.getByRole("heading", { name: "Connect this browser?" })).toHaveCount(0);

  await rig.options.fill("#core", rig.server.coreUrl);
  await rig.options.fill("#code", "000-000-000");
  await rig.options.click("#pair button[type=submit]");
  await expect(rig.options.getByRole("status")).toContainText("not valid or has expired");

  await rig.options.fill("#core", "javascript:alert(1)");
  await rig.options.fill("#code", "123-456-789");
  await rig.options.evaluate(() => (document.getElementById("pair") as HTMLFormElement).setAttribute("novalidate", ""));
  await rig.options.click("#pair button[type=submit]");
  await expect(rig.options.getByRole("status")).toContainText("not a Resana address");

  await rig.pair();
  await rig.options.getByRole("button", { name: "Disconnect this browser" }).click();
  await expect(rig.options.getByRole("heading", { name: "Connect this browser", exact: true })).toBeVisible();
  const stored = await rig.options.evaluate(() => chrome.storage.local.get(null));
  expect(stored.token).toBeUndefined();
});

test("a page that is not a Resana page cannot start pairing, and the panel stays off ordinary sites", async ({ rig }) => {
  const page = await rig.context.newPage();
  await page.goto("https://portal.fixture.test/");
  await page.evaluate((core) => window.postMessage({ source: "resana-web", type: "pair", core, code: "123-456-789" }, location.origin), rig.server.coreUrl);
  await page.waitForTimeout(800);
  await expect(rig.options.getByRole("heading", { name: "Connect this browser?" })).toHaveCount(0);
  await expect(page.locator("[data-resana-overlay]")).toHaveCount(0);
});

test("a personal-data form on any site is filled from a new hire when the person opens the panel", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    tools: {
      "pazira.list_new_hires": { items: [{ id: "nh_1", name: "Kian Sharifi", role: "Support specialist", start_date: "2026-11-22" }] },
      "pazira.get_new_hire_form": { fields: { first_name: "کیان", last_name: "شریفی", national_id: "0012345678", mobile: "09121234567", email: "kian@fixture.test", iban: "IR062960000000100324200001", role: "کارشناس پشتیبانی" } },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://portal.fixture.test/hr/new");
  await page.bringToFront();
  const worker = rig.context.serviceWorkers()[0]!;
  await expect
    .poll(() =>
      worker.evaluate(async () => {
        const tabs = await chrome.tabs.query({ url: "https://portal.fixture.test/*" });
        return chrome.tabs.sendMessage(tabs[0]!.id!, { type: "open-panel" }).then(
          () => true,
          () => false,
        );
      }),
    )
    .toBe(true);
  const overlay = page.locator("[data-resana-overlay]");
  await expect(overlay.getByRole("heading", { name: "Fill this form from a new hire" })).toBeVisible();
  await overlay.locator(".rs-item", { hasText: "Kian Sharifi" }).getByRole("button", { name: "Fill" }).click();
  await expect(overlay.getByRole("status")).toContainText("7 fields filled");
  await expect(page.locator("#fn")).toHaveValue("کیان");
  await expect(page.locator("#nid")).toHaveValue("0012345678");
  await expect(page.locator("#sheba")).toHaveValue("IR062960000000100324200001");
  await expect(page.locator("#pos")).toHaveValue("کارشناس پشتیبانی");
  expect((await rig.state()).calls.map((call: any) => call.tool)).toEqual(["pazira.list_new_hires", "pazira.get_new_hire_form"]);
});

test("protected fields the person may see only masked are left empty for them to type", async ({ rig }) => {
  await rig.pair();
  await rig.set({
    tools: {
      "pazira.list_new_hires": { items: [{ id: "nh_1", name: "Kian Sharifi", role: "Support specialist", start_date: "2026-11-22" }] },
      "pazira.get_new_hire_form": {
        fields: { first_name: "کیان", last_name: "شریفی", national_id: "001•••678", mobile: "0912***4567", email: "•••", role: "کارشناس پشتیبانی" },
        withheld: ["national_id", "mobile", "email"],
      },
    },
  });
  const page = await rig.context.newPage();
  await page.goto("https://portal.fixture.test/hr/new");
  await page.bringToFront();
  const worker = rig.context.serviceWorkers()[0]!;
  await expect
    .poll(() =>
      worker.evaluate(async () => {
        const tabs = await chrome.tabs.query({ url: "https://portal.fixture.test/*" });
        return chrome.tabs.sendMessage(tabs[0]!.id!, { type: "open-panel" }).then(
          () => true,
          () => false,
        );
      }),
    )
    .toBe(true);
  const overlay = page.locator("[data-resana-overlay]");
  await overlay.locator(".rs-item", { hasText: "Kian Sharifi" }).getByRole("button", { name: "Fill" }).click();
  await expect(overlay.getByRole("status")).toContainText("3 fields filled");
  await expect(overlay.getByRole("status")).toContainText("3 protected fields are left for you");
  await expect(page.locator("#fn")).toHaveValue("کیان");
  await expect(page.locator("#nid")).toHaveValue("");
  await expect(page.locator("#mob")).toHaveValue("");
});
