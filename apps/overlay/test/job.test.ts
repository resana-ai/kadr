import { describe, expect, it } from "vitest";
import { discover } from "../src/engine/fields";
import { fillJob, findJobForm, findSubmit, hasCaptcha, needsSignIn, readOutcome } from "../src/engine/job";
import { BUILT_IN } from "../src/shared/config";
import { JOB, page, value } from "./helpers";

const labelOf = (form: NonNullable<ReturnType<typeof findJobForm>>, field: string) => {
  const el = form.assigned.get(field)?.el;
  return el ? el.id || el.getAttribute("name") || el.getAttribute("data-field") || el.className : null;
};

describe("a classic server-rendered form with label[for]", () => {
  it("finds every field by its Persian label", () => {
    page("jobinja", "new-job.html");
    const form = findJobForm(document, BUILT_IN);
    expect(form).not.toBeNull();
    if (!form) return;
    expect(form.root.id).toBe("job-form");
    expect(labelOf(form, "title")).toBe("jtitle");
    expect(labelOf(form, "description")).toBe("jdesc");
    expect(labelOf(form, "category")).toBe("jcat");
    expect(labelOf(form, "city")).toBe("jcity");
    expect(labelOf(form, "employment_type")).toBe("jtype");
    expect(labelOf(form, "seniority")).toBe("jexp");
    expect(labelOf(form, "salary_min")).toBe("jsal");
    expect(labelOf(form, "skills")).toBe("jskills");
    expect(labelOf(form, "apply_url")).toBe("jlink");
    expect(findSubmit(form, BUILT_IN)?.textContent).toBe("انتشار آگهی");
  });

  it("fills it and says which required field it could not decide", async () => {
    page("jobinja", "new-job.html");
    const form = findJobForm(document, BUILT_IN);
    if (!form) throw new Error("no form");
    const report = await fillJob(form, JOB, BUILT_IN);
    expect(value("#jtitle")).toBe(JOB.title);
    expect(value("#jcity")).toBe("thr");
    expect(value("#jtype")).toBe("full");
    expect(value("#jexp")).toBe("3");
    expect(value("#jsal")).toBe("60");
    expect(value("#jlink")).toBe(JOB.apply_url);
    expect(value("#jskills")).toBe("Python، FastAPI، PostgreSQL");
    const text = value("#jdesc");
    expect(text).toContain("درباره‌ی نقش");
    expect(text).toContain("• طراحی سرویس با FastAPI");
    expect(text).toContain("• حداقل سه سال تجربه");
    expect(text).not.toContain("#");
    expect(text).not.toContain("**");
    expect(report.requiredEmpty).toEqual(["دسته‌بندی شغلی"]);
    expect(report.confident).toBe(false);
    expect(report.skipped).toContainEqual({ field: "category", reason: "no_matching_option" });
  });

  it("asks the classifier for a choice it cannot match by name", async () => {
    page("jobinja", "new-job.html");
    const form = findJobForm(document, BUILT_IN);
    if (!form) throw new Error("no form");
    const asked: string[][] = [];
    const report = await fillJob(form, JOB, BUILT_IN, async (field, options) => {
      asked.push([field, ...options]);
      return "وب، برنامه‌نویسی و نرم‌افزار";
    });
    expect(asked).toHaveLength(1);
    expect(asked[0]?.[0]).toBe("category");
    expect(asked[0]).toHaveLength(6);
    expect(value("#jcat")).toBe("1");
    expect(report.requiredEmpty).toEqual([]);
    expect(report.confident).toBe(true);
  });
});

describe("a script-driven form whose labels are plain blocks above the inputs", () => {
  it("still finds the fields, the radio groups and the editor", () => {
    page("jobvision", "new-job.html");
    const form = findJobForm(document, BUILT_IN);
    expect(form).not.toBeNull();
    if (!form) return;
    expect(labelOf(form, "title")).toBe("title");
    expect(labelOf(form, "category")).toBe("category");
    expect(labelOf(form, "city")).toBe("city");
    expect(labelOf(form, "description")).toBe("description");
    expect(labelOf(form, "salary_min")).toBe("salary_min");
    expect(labelOf(form, "salary_max")).toBe("salary_max");
    expect(labelOf(form, "apply_url")).toBe("apply_url");
    expect(form.assigned.get("employment_type")?.kind).toBe("radio");
    expect(form.assigned.get("remote_type")?.kind).toBe("radio");
    expect(form.assigned.get("description")?.kind).toBe("rich");
    expect(form.assigned.get("category")?.kind).toBe("combobox");
    expect(findSubmit(form, BUILT_IN)?.id).toBe("publish");
  });

  it("checks the right radios, writes toman and puts lists in the editor", async () => {
    page("jobvision", "new-job.html");
    const form = findJobForm(document, BUILT_IN);
    if (!form) throw new Error("no form");
    await fillJob(form, JOB, BUILT_IN);
    expect((document.querySelector("input[name=contract]:checked") as HTMLInputElement).value).toBe("FULL");
    expect((document.querySelector("input[name=workplace]:checked") as HTMLInputElement).value).toBe("HYBRID");
    expect(value("[data-field=salary_min]")).toBe("60000000");
    expect(value("[data-field=salary_max]")).toBe("90000000");
    const editor = document.querySelector("[data-field=description]") as HTMLElement;
    expect(editor.querySelectorAll("li")).toHaveLength(4);
    expect(editor.querySelector("strong")?.textContent).toBe("درباره‌ی نقش");
    expect(editor.innerHTML).not.toContain("<script");
  });
});

describe("an English form that only has placeholders, legends and aria labels", () => {
  it("is understood without a single label element on the main fields", async () => {
    page("quera", "new-job.html");
    const form = findJobForm(document, BUILT_IN);
    if (!form) throw new Error("no form");
    expect(labelOf(form, "title")).toBe("position");
    expect(form.assigned.get("description")?.kind).toBe("rich");
    expect(labelOf(form, "city")).toBe("town");
    expect(labelOf(form, "employment_type")).toBe("cooperation");
    expect(labelOf(form, "skills")).toBe("tag-input");
    const report = await fillJob(form, { ...JOB, title: "Senior Backend Developer", locale: "en" }, BUILT_IN);
    expect(value("input[name=position]")).toBe("Senior Backend Developer");
    expect(value("select[name=cooperation]")).toBe("ft");
    expect((document.querySelector("input[name=wp]:checked") as HTMLInputElement).value).toBe("hybrid");
    expect((document.querySelector("input[name=lvl]:checked") as HTMLInputElement).value).toBe("senior");
    expect(value("#smin")).toBe("60000000");
    expect(value("#smax")).toBe("90000000");
    expect(value("#link")).toBe(JOB.apply_url);
    expect(value("input[name=town]")).toBe("تهران");
    expect(report.confident).toBe(true);
    expect(findSubmit(form, BUILT_IN)?.textContent).toBe("Publish");
  });
});

describe("a multi-step wizard", () => {
  it("has no job form on the category step and one on the details step", async () => {
    page("divar", "new.html");
    expect(findJobForm(document, BUILT_IN)).toBeNull();
    (document.getElementById("step1") as HTMLElement).hidden = true;
    (document.getElementById("step2") as HTMLElement).hidden = false;
    const form = findJobForm(document, BUILT_IN);
    if (!form) throw new Error("no form");
    expect(labelOf(form, "title")).toBe("dtitle");
    expect(labelOf(form, "description")).toBe("ddesc");
    expect(form.assigned.get("remote_type")?.kind).toBe("checkbox");
    const long = { ...JOB, title: "ت".repeat(90), remote_type: "remote" };
    await fillJob(form, long, BUILT_IN);
    expect(value("#dtitle")).toHaveLength(60);
    expect(value("#dtitle").endsWith("…")).toBe(true);
    expect(value("#dcity")).toBe("تهران");
    expect(value("#dtype")).toBe("full");
    expect((document.getElementById("dremote") as HTMLInputElement).checked).toBe(true);
    expect(value("#dsalary")).toBe("60000000");
  });

  it("leaves the remote box alone for an on-site job", async () => {
    page("divar", "new.html");
    (document.getElementById("step2") as HTMLElement).hidden = false;
    const form = findJobForm(document, BUILT_IN);
    if (!form) throw new Error("no form");
    await fillJob(form, { ...JOB, remote_type: "onsite" }, BUILT_IN);
    expect((document.getElementById("dremote") as HTMLInputElement).checked).toBe(false);
  });
});

describe("reading what happened", () => {
  it("knows a sign-in wall and a captcha", () => {
    document.body.innerHTML = '<form><input name="user"><input type="password" name="pass"><button>ورود</button></form>';
    expect(needsSignIn(document, BUILT_IN)).toBe(true);
    expect(findJobForm(document, BUILT_IN)).toBeNull();
    document.body.innerHTML = '<form><input name="title"><div class="g-recaptcha" data-sitekey="x"></div></form>';
    expect(needsSignIn(document, BUILT_IN)).toBe(false);
    expect(hasCaptcha(document)).toBe(true);
  });

  it("tells a published job from a rejected form and from no answer", () => {
    const before = { url: "about:blank#form" };
    document.body.innerHTML = '<div class="toast" role="status">آگهی شما با موفقیت ثبت شد</div>';
    expect(readOutcome(document, before).state).toBe("published");
    document.body.innerHTML = '<div class="alert" role="alert">خطا: عنوان الزامی است</div><form><textarea></textarea></form>';
    expect(readOutcome(document, before)).toMatchObject({ state: "rejected", message: "خطا: عنوان الزامی است" });
    document.body.innerHTML = "<form><textarea></textarea></form>";
    expect(readOutcome(document, before).state).toBe("unknown");
  });

  it("reads a success notice as success even when it says “is” or «است»", () => {
    const before = { url: "about:blank#form" };
    for (const notice of [
      "Job posted successfully. It is live now.",
      "آگهی شما با موفقیت ثبت شد و در صف انتشار است.",
      "Your job has been published",
    ]) {
      document.body.innerHTML = `<div class="toast" role="status">${notice}</div>`;
      expect(readOutcome(document, before).state, notice).toBe("published");
    }
    for (const notice of ["Title is required", "وارد کردن عنوان الزامی است", "Error: invalid salary"]) {
      document.body.innerHTML = `<div role="alert">${notice}</div><form><textarea></textarea></form>`;
      expect(readOutcome(document, before).state, notice).toBe("rejected");
    }
  });

  it("does not mistake hidden or disabled controls for fields", () => {
    document.body.innerHTML =
      '<form><input type="hidden" name="csrf"><div hidden><label for="a">عنوان شغلی</label><input id="a"></div><label for="b">عنوان شغلی</label><input id="b" disabled><input type="password"></form>';
    expect(discover(document)).toHaveLength(0);
  });
});
