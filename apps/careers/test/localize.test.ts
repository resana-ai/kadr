import { describe, expect, it } from "vitest";
import { accentInk, careerFilters, jobTitle, localePrefix, orgName, pick, pickList, safeAccent } from "@/lib/localize";

it("preserves only the public context for the same kind of page", () => {
  const query = new URLSearchParams("city=تهران&ref=job-42&t=test&preview=hidden&phone=1234&step=private");
  expect(careerFilters("/c/team", query)).toEqual({ city: "تهران" });
  expect(careerFilters("/c/team/jobs/dev/apply", query)).toEqual({ ref: "job-42", t: "test" });
  query.append("t", "repeated");
  query.set("ref", "a&b");
  expect(careerFilters("/c/team/jobs/dev", query)).toEqual({});
  expect(careerFilters("/p/opaque", query)).toEqual({});
});

it("chooses a legible ink for light and dark company branding", () => {
  expect(accentInk("#777777")).toBe("#000");
  expect(accentInk("#006040")).toBe("#fff");
  expect(accentInk("#eeff00")).toBe("#000");
});

describe("pick", () => {
  it("prefers the requested language and falls back to the other", () => {
    expect(pick({ en: "Hello", fa: "سلام" }, "en")).toBe("Hello");
    expect(pick({ en: "Hello", fa: "سلام" }, "fa")).toBe("سلام");
    expect(pick({ en: "", fa: "سلام" }, "en")).toBe("سلام");
    expect(pick({ en: "Hello", fa: "" }, "fa")).toBe("Hello");
    expect(pick("plain", "fa")).toBe("plain");
    expect(pick(null, "en")).toBe("");
  });

  it("drops empty entries from lists", () => {
    expect(pickList([{ en: "One", fa: "یک" }, { en: "", fa: "" }], "en")).toEqual(["One"]);
    expect(pickList(undefined, "fa")).toEqual([]);
  });
});

describe("names", () => {
  it("uses English variants only for English", () => {
    expect(orgName({ name: "دیجی‌نو", name_en: "DigiNow" }, "en")).toBe("DigiNow");
    expect(orgName({ name: "دیجی‌نو", name_en: "DigiNow" }, "fa")).toBe("دیجی‌نو");
    expect(orgName({ name: "DigiNow", name_en: null }, "en")).toBe("DigiNow");
    expect(jobTitle({ title: "Backend Engineer", title_en: null }, "fa")).toBe("Backend Engineer");
    expect(jobTitle({ title: "مهندس داده", title_en: "Data Engineer" }, "en")).toBe("Data Engineer");
  });
});

describe("routing helpers", () => {
  it("serves English at the root and Persian under /fa", () => {
    expect(localePrefix("en")).toBe("");
    expect(localePrefix("fa")).toBe("/fa");
  });

  it("only accepts six-digit hex accents", () => {
    expect(safeAccent("#0E7490")).toBe("#0E7490");
    expect(safeAccent("red")).toBeNull();
    expect(safeAccent("#fff")).toBeNull();
    expect(safeAccent("#0E7490;background:url(x)")).toBeNull();
    expect(safeAccent(undefined)).toBeNull();
  });
});
