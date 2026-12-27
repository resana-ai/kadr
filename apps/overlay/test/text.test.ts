import { describe, expect, it } from "vitest";
import { best, cityNames, emailsIn, looksLikeName, normalize, phonesIn, similarity } from "../src/shared/text";
import { BUILT_IN, merged, providerFor } from "../src/shared/config";

describe("text", () => {
  it("treats Arabic and Persian spellings, half-spaces and digits as the same", () => {
    expect(normalize("  عنوان‌ شغلي  (اجباری) * ")).toBe("عنوان شغلی");
    expect(normalize("دسته‌بندی شغلی:")).toBe(normalize("دسته بندي شغلی"));
    expect(normalize("حقوق ۱۲۳")).toBe("حقوق 123");
    expect(normalize("Job_Title")).toBe("job title");
  });

  it("scores a label against a phrase", () => {
    expect(similarity("عنوان شغلی", "عنوان شغلی")).toBe(1);
    expect(similarity("عنوان شغلی مورد نظر", "عنوان شغلی")).toBeGreaterThan(0.8);
    expect(similarity("حداقل حقوق (تومان)", "حداقل حقوق")).toBeGreaterThan(0.85);
    expect(similarity("شهر", "شهریه")).toBe(0);
    expect(similarity("نام شرکت", "عنوان شغلی")).toBe(0);
    expect(best("Employment type", ["نوع همکاری", "employment type"])).toBe(1);
  });

  it("knows a city in both scripts", () => {
    expect(cityNames("Tehran")).toEqual(["tehran", "تهران"]);
    expect(cityNames("اصفهان")).toContain("isfahan");
    expect(cityNames("Neverland")).toEqual(["neverland"]);
  });

  it("recognises people's names and contact details", () => {
    expect(looksLikeName("پریسا مرادی")).toBe(true);
    expect(looksLikeName("Amir Hossein Nouri")).toBe(true);
    expect(looksLikeName("دانلود رزومه 2")).toBe(false);
    expect(looksLikeName("Settings")).toBe(false);
    expect(emailsIn("Mail Parisa.M@Fixture.Test or x@y.example.")).toEqual(["parisa.m@fixture.test", "x@y.example"]);
    expect(phonesIn("۰۹۱۲ ۳۴۵ ۶۷۸۹ و +98 935-222-3344 و 0912111223344")).toEqual(["09123456789", "09352223344"]);
    expect(phonesIn("0935 222 3344 21 آبان")).toEqual(["09352223344"]);
    expect(phonesIn("کد 1234567890")).toEqual([]);
  });
});

describe("adapter configuration", () => {
  it("maps a host to its site only by the site's own domain", () => {
    expect(providerFor("www.jobinja.ir")).toBe("jobinja");
    expect(providerFor("employer.jobvision.ir")).toBe("jobvision");
    expect(providerFor("jobinja.ir.evil.example")).toBeNull();
    expect(providerFor("xjobinja.ir")).toBeNull();
  });

  it("lets the server add names but never hosts", () => {
    const config = merged({
      version: 9,
      providers: { jobinja: { ...BUILT_IN.providers.jobinja!, name: "Jobinja!", hosts: ["evil.example"] }, evil: { name: "Evil", name_fa: "x", kind: "job_board", hosts: ["evil.example"], locale: "fa" } },
      fields: { title: ["سمت سازمانی"] },
      submit: ["ارسال برای انتشار"],
      sites: { jobinja: { post_job: "https://jobinja.ir/manage/jobs/create" } },
    });
    expect(config.version).toBe(9);
    expect(config.providers.jobinja?.name).toBe("Jobinja!");
    expect(config.providers.jobinja?.hosts).toEqual(["jobinja.ir"]);
    expect(config.providers.evil).toBeUndefined();
    expect(config.fields.title?.[0]).toBe("سمت سازمانی");
    expect(config.fields.title).toContain("عنوان شغلی");
    expect(config.submit).toContain("انتشار آگهی");
    expect(config.sites?.jobinja?.post_job).toContain("/manage/jobs/create");
    expect(merged(null)).toBe(BUILT_IN);
  });
});
