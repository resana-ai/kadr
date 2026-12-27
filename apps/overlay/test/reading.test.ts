import { describe, expect, it } from "vitest";
import { extractApplicants, looksLikeApplicants } from "../src/engine/applicants";
import { findComposer, insertMessage } from "../src/engine/compose";
import { fillPerson, looksLikePersonForm } from "../src/engine/person";
import { extractProfile, looksLikeProfile } from "../src/engine/profile";
import { page, value } from "./helpers";

function head(site: string, file: string): void {
  page(site, file);
}

describe("profiles", () => {
  it("reads only an X profile header matching the displayed handle", () => {
    document.body.innerHTML = '<main><div data-testid="UserName"><span>مریم موسوی</span><span>@maryam</span></div>' +
      '<div data-testid="UserDescription">Backend engineer</div><article>someone@fixture.test</article></main>';
    const url = "https://x.com/maryam?ref=example";
    expect(looksLikeProfile(document, "x", url)).toBe(true);
    expect(looksLikeProfile(document, "x", "https://x.com/maryam/status/1")).toBe(false);
    expect(extractProfile(document, "x", "https://x.com/another")).toBeNull();
    expect(extractProfile(document, "x", url)).toMatchObject({
      name: "مریم موسوی",
      headline: "Backend engineer",
      emails: [],
      links: ["https://x.com/maryam"],
    });
  });

  it("reads a LinkedIn-style profile from its headings and sections", () => {
    head("linkedin", "profile.html");
    const url = "https://www.linkedin.com/in/parisa-moradi/?utm=1#x";
    expect(looksLikeProfile(document, "linkedin", url)).toBe(true);
    expect(looksLikeProfile(document, "linkedin", "https://www.linkedin.com/feed/")).toBe(false);
    const profile = extractProfile(document, "linkedin", url);
    expect(profile).toMatchObject({
      name: "Parisa Moradi",
      headline: "Senior Backend Engineer at Tapsell · Python, distributed systems",
      location: "Tehran, Tehran Province, Iran",
      skills: ["Python", "PostgreSQL", "Kubernetes"],
      source: { provider: "linkedin", url: "https://www.linkedin.com/in/parisa-moradi/" },
    });
    expect(profile?.summary).toContain("eight years of experience");
    expect(profile?.experience).toEqual([
      { title: "Senior Backend Engineer", company: "Tapsell", from: "Mar 2022", to: "Present" },
      { title: "Backend Engineer", company: "Digikala", from: "Jan 2018", to: "Feb 2022" },
    ]);
  });

  it("reads a GitHub-style profile from its vcard and repositories", () => {
    head("github", "profile.html");
    expect(looksLikeProfile(document, "github", "https://github.com/amirnouri")).toBe(true);
    expect(looksLikeProfile(document, "github", "https://github.com/amirnouri/tracekit")).toBe(false);
    const profile = extractProfile(document, "github", "https://github.com/amirnouri");
    expect(profile).toMatchObject({
      name: "Amir Nouri",
      headline: "Go and Rust, observability, open source maintainer",
      location: "Isfahan, Iran",
      emails: ["amir.nouri@fixture.test"],
      skills: ["Go", "Rust"],
      experience: [{ title: "", company: "snapp-cab" }],
    });
    expect(profile?.links).toContain("https://github.com/amirnouri");
    expect(profile?.links).toContain("https://amirnouri.fixture.test/");
  });

  it("falls back to structured data and plain text on a site it has never seen", () => {
    const raw = `<h1>نگار احمدی</h1><p>طراح محصول با تمرکز روی محصولات مالی. تماس: ۰۹۱۲ ۳۴۵ ۶۷۸۹</p>
      <script type="application/ld+json">{"@graph": [{"@type": "WebSite"}, {"@type": "Person", "name": "نگار احمدی", "jobTitle": "طراح ارشد محصول",
      "address": {"addressLocality": "شیراز"}, "worksFor": {"name": "کافه‌بازار"}, "sameAs": ["https://dribbble.com/negar-fixture"],
      "knowsAbout": ["Figma", "User research"], "email": "mailto:negar@fixture.test"}]}</script>`;
    document.body.innerHTML = raw;
    const profile = extractProfile(document, "web", "https://negar.fixture.test/about");
    expect(profile).toMatchObject({
      name: "نگار احمدی",
      headline: "طراح ارشد محصول",
      location: "شیراز",
      emails: ["negar@fixture.test"],
      phones: ["09123456789"],
      skills: ["Figma", "User research"],
      experience: [{ title: "طراح ارشد محصول", company: "کافه‌بازار" }],
    });
    expect(looksLikeProfile(document, "web", "https://negar.fixture.test/about")).toBe(true);
  });

  it("does not invent a person on a page without one", () => {
    document.body.innerHTML = "<h1>Pricing plans 2026</h1><p>Contact sales@fixture.test</p>";
    expect(extractProfile(document, "web", "https://x.fixture.test/pricing")).toBeNull();
  });
});

describe("applicants", () => {
  it("reads a table of applicants with contacts, dates and résumé links", () => {
    page("jobinja", "applicants.html");
    const base = "https://jobinja.ir/manage/jobs/Ab12/applicants";
    expect(looksLikeApplicants(document, base)).toBe(true);
    expect(extractApplicants(document, base)).toEqual([
      {
        name: "پریسا مرادی",
        email: "parisa.moradi@fixture.test",
        phone: "09121112233",
        resume_url: "https://jobinja.ir/manage/resumes/101/download",
        profile_url: "https://jobinja.ir/manage/resumes/101",
        applied_at: "2026-11-12T08:30:00+03:30",
        external_id: "ap-101",
      },
      {
        name: "کامران فرهادی",
        email: undefined,
        phone: "09352223344",
        resume_url: "https://jobinja.ir/manage/resumes/102/download",
        profile_url: "https://jobinja.ir/manage/resumes/102",
        applied_at: "2026-11-12T10:05:00+03:30",
        external_id: "ap-102",
      },
      {
        name: "شیرین احمدی",
        email: "shirin@fixture.test",
        phone: undefined,
        resume_url: "https://jobinja.ir/manage/resumes/103/download",
        profile_url: "https://jobinja.ir/manage/resumes/103",
        applied_at: "2026-11-13T07:45:00+03:30",
        external_id: "ap-103",
      },
    ]);
  });

  it("reads cards and leaves out the card that is not a person", () => {
    page("jobvision", "applicants.html");
    const people = extractApplicants(document, "https://jobvision.ir/employer/jobs/9/candidates");
    expect(people.map((person) => person.name)).toEqual(["امید کرمی", "ندا شفیعی"]);
    expect(people[0]).toMatchObject({
      email: "omid.karami@fixture.test",
      phone: "09127778899",
      resume_url: "https://jobvision.ir/employer/candidates/c-1/cv.pdf",
      profile_url: "https://jobvision.ir/employer/candidates/c-1",
      external_id: "c-1",
    });
  });

  it("is not fooled by a page that only lists jobs", () => {
    document.body.innerHTML = "<h1>آگهی‌های من</h1><ul><li><a href='/jobs/1'>توسعه‌دهنده‌ی بک‌اند</a></li><li><a href='/jobs/2'>طراح محصول</a></li></ul>";
    expect(looksLikeApplicants(document, "https://jobinja.ir/manage/jobs")).toBe(false);
  });
});

describe("a personal-data form", () => {
  it("is recognised and filled from a new hire's record", () => {
    page("generic", "hr-portal.html");
    expect(looksLikePersonForm(document)).toBe(true);
    const filled = fillPerson(document, {
      first_name: "کیان",
      last_name: "شریفی",
      national_id: "0012345678",
      birth_date: "1374/03/12",
      mobile: "09121234567",
      email: "kian.sharifi@fixture.test",
      iban: "IR062960000000100324200001",
      postal_code: "1234567890",
      address: "تهران، خیابان ولیعصر",
      role: "کارشناس پشتیبانی",
      start_date: "1405/09/01",
    });
    expect(value("#fn")).toBe("کیان");
    expect(value("#ln")).toBe("شریفی");
    expect(value("#nid")).toBe("0012345678");
    expect(value("#bd")).toBe("1374/03/12");
    expect(value("#mob")).toBe("09121234567");
    expect(value("#em")).toBe("kian.sharifi@fixture.test");
    expect(value("#sheba")).toBe("IR062960000000100324200001");
    expect(value("#pc")).toBe("1234567890");
    expect(value("#adr")).toBe("تهران، خیابان ولیعصر");
    expect(value("#pos")).toBe("کارشناس پشتیبانی");
    expect(value("#sd")).toBe("1405/09/01");
    expect(filled).toHaveLength(11);
  });

  it("is not seen in a job form or a newsletter box", () => {
    page("jobinja", "new-job.html");
    expect(looksLikePersonForm(document)).toBe(false);
    document.body.innerHTML = '<form><label for="n">نام</label><input id="n"><label for="e">ایمیل</label><input id="e"></form>';
    expect(looksLikePersonForm(document)).toBe(false);
  });
});

describe("a message box", () => {
  it("is found and receives the drafted text", () => {
    head("linkedin", "profile.html");
    const box = findComposer(document);
    expect(box?.className).toBe("msg-form__contenteditable");
    if (!box) return;
    expect(insertMessage(box, "Hi Parisa,\nWe have a backend role that fits your experience.")).toBe(true);
    expect(box.textContent).toContain("We have a backend role");
  });
});
