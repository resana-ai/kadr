import { expect, it } from "vitest";
import { launchUrl, publicRoles } from "@/lib/copilot-launcher";

const base = "https://accounts.example/copilot";
const org = "org_06H5K1P585V259SWNFDK6AWE3R";
const subject = "طراح نرم‌افزار C++";

it("prefills a user-reviewed playbook with context visible only in the fragment", () => {
  const url = new URL(launchUrl(base, org, subject, "fa")!);
  expect(url.origin + url.pathname).toBe(base);
  expect(Object.fromEntries(url.searchParams)).toEqual({
    lang: "fa",
    org,
    playbook: "channel_review",
  });
  expect(Object.fromEntries(new URLSearchParams(url.hash.slice(1)))).toEqual({ job: subject });
  expect(launchUrl(base, org, subject, "en", "kadr_roles")).toContain("playbook=kadr_roles");
});

it("omits a launch for missing settings, unsafe protocols or unrelated organizations", () => {
  for (const url of [
    undefined,
    "",
    "invalid",
    "javascript:alert(1)",
    "http://public.example/copilot",
    "https://n:p@a.example/copilot",
    base + "?goal=x",
    base + "#job=other",
    base + "/other",
  ]) {
    expect(launchUrl(url, org, subject, "fa")).toBeNull();
  }
  for (const id of [null, undefined, "", "biz_06H5K1P585V259SWNFDK6AWE3R", "org_bob@example.com"]) {
    expect(launchUrl(base, id, subject, "en")).toBeNull();
  }
});

it("does not send contact details or unsupported title formats", () => {
  for (const id of [
    "",
    "app_06H5K1GFN5TBK1MTNVRA5BD9V0",
    "owner@example.com",
    "۰۹۱۲۳۴۵۶۷۸۹",
    "0123456789",
    "https://example.com",
    subject + "&goal=send",
    "a".repeat(101),
  ]) {
    expect(launchUrl(base, org, id, "en")).toBeNull();
  }
});
it("only presents distinct published, still-open roles on the careers site", () => {
  const posting = {
    id: "posting",
    channel: "careers",
    label: "website",
    mode: "careers",
    status: "published",
    applies: 0,
  };
  const job = { title: subject, status: "open", published_at: "2026-12-03", channels: [posting] };
  expect(
    publicRoles([
      job,
      job,
      { ...job, title: "Internal", status: "draft" },
      { ...job, title: "Closed", status: "closed" },
      { ...job, title: "Later", published_at: null },
      { ...job, title: "Hidden", channels: [{ ...posting, status: "removed" }] },
      { ...job, title: "Sourced", channels: [{ ...posting, channel: "private" }] },
    ]),
  ).toEqual([subject]);
});
