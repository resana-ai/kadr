import { extractApplicants } from "../engine/applicants";
import { findComposer, insertMessage } from "../engine/compose";
import { visible } from "../engine/fields";
import { pause } from "../engine/fill";
import type { Classifier, JobForm } from "../engine/job";
import { fillJob, findButton, findJobForm, findSubmit, hasCaptcha, needsSignIn, readOutcome } from "../engine/job";
import { fillPerson } from "../engine/person";
import { extractProfile } from "../engine/profile";
import { providerFor } from "../shared/config";
import type { RunningTask } from "../shared/messages";
import { clip } from "../shared/text";
import type { Adapters, AssistAnswer, FillReport, JobPayload, Task, TaskResult } from "../shared/types";
import { ask } from "./bus";
import { attachResumes } from "./resumes";

const FIND_MS = 9000;
const OUTCOME_MS = 25_000;
const STEPS = 4;

export interface RunContext {
  adapters: Adapters;
  autoSubmit: boolean;
  note: (text: string) => void;
}

async function until<T>(read: () => T | null | undefined | false, ms: number, every = 250): Promise<T | null> {
  const deadline = Date.now() + ms;
  for (;;) {
    const value = read();
    if (value) return value;
    if (Date.now() >= deadline) return null;
    await pause(every);
  }
}

function press(el: HTMLElement): void {
  el.scrollIntoView({ block: "center" });
  el.click();
}

function classifier(product: string): Classifier {
  return async (field, options, job) => {
    if (options.length < 2) return null;
    const labels = options.slice(0, 12).map((label, index) => ({ value: `o${index}`, description: clip(label, 190) }));
    try {
      const answer = await ask<AssistAnswer>({
        type: "assist",
        body: {
          product: ["kadr", "pazira", "moaref", "fori", "ahanroba", "niroo"].includes(product) ? product : "core",
          surface: `overlay.${field}`,
          task: "classify",
          title: job.title,
          context: { title: job.title, description: clip(job.description, 1500), skills: job.skills ?? [], category: job.category ?? null },
          labels,
          instruction: `Choose the ${field} option that fits this job best.`,
        },
      });
      const index = Number((answer.label?.value ?? "").replace(/^o/, ""));
      return answer.label && (answer.label.confidence ?? 0) >= 0.5 && Number.isInteger(index) ? (options[index] ?? null) : null;
    } catch {
      return null;
    }
  };
}

async function reach(ctx: RunContext): Promise<JobForm | null> {
  let form = await until(() => findJobForm(document, ctx.adapters), 2500);
  for (let hop = 0; hop < 3 && !form; hop += 1) {
    const door = findButton(document, ctx.adapters.job_category) ?? findButton(document, ctx.adapters.entry) ?? link(ctx.adapters.entry);
    if (!door) break;
    ctx.note("Opening the job form");
    press(door);
    form = await until(() => findJobForm(document, ctx.adapters), 4000);
  }
  return form ?? (await until(() => findJobForm(document, ctx.adapters), FIND_MS - 2500));
}

function link(phrases: readonly string[]): HTMLElement | null {
  const wanted = phrases.map((phrase) => phrase.toLowerCase());
  for (const a of document.querySelectorAll<HTMLAnchorElement>("a[href]")) {
    const text = (a.textContent ?? "").replace(/\s+/g, " ").trim().toLowerCase();
    if (text && visible(a) && wanted.some((phrase) => text === phrase || text.includes(phrase)) && a.origin === location.origin) return a;
  }
  return null;
}

async function outcome(task: Task, before: string, report: Pick<FillReport, "filled" | "skipped"> | null): Promise<TaskResult> {
  const settled = await until(() => {
    const seen = readOutcome(document, { url: before });
    return seen.state === "unknown" ? null : seen;
  }, OUTCOME_MS);
  if (!settled) {
    return { outcome: "failed", error_code: "unconfirmed", error: "The form was sent but the site did not confirm it", retryable: false };
  }
  if (settled.state === "rejected") {
    return { outcome: "attention", error_code: "review_required", error: clip(settled.message || "The site did not accept the form", 280) };
  }
  return {
    outcome: "done",
    result: {
      url: settled.url,
      manage_url: location.href.split("#")[0],
      applicants_url: applicantsLink(),
      message: clip(settled.message, 200),
      filled: report?.filled.map((item) => item.field) ?? [],
      skipped: report?.skipped ?? [],
      provider: task.provider,
    },
  };
}

const APPLICANTS = /رزومه|متقاضی|کارجو|درخواست‌ها|applicants|candidates|applications|resumes/i;

function applicantsLink(): string | null {
  for (const a of document.querySelectorAll<HTMLAnchorElement>("a[href]")) {
    if (a.origin === location.origin && visible(a) && APPLICANTS.test(a.textContent ?? "")) return a.href;
  }
  return null;
}

async function publish(task: Task, ctx: RunContext): Promise<TaskResult> {
  const payload = task.payload ?? {};
  const job = payload.job as JobPayload | undefined;
  if (!job?.title || !job.description) return { outcome: "failed", error_code: "bad_payload", error: "The task has no job to post" };
  if (needsSignIn(document, ctx.adapters)) {
    return { outcome: "attention", error_code: "sign_in_required", error: `Sign in to ${ctx.adapters.providers[task.provider]?.name ?? task.provider} in this browser` };
  }
  ctx.note("Looking for the job form");
  let form = await reach(ctx);
  if (!form) {
    if (needsSignIn(document, ctx.adapters)) {
      return { outcome: "attention", error_code: "sign_in_required", error: `Sign in to ${ctx.adapters.providers[task.provider]?.name ?? task.provider} in this browser` };
    }
    return { outcome: "attention", error_code: "page_unknown", error: "Open the page where a new job is posted; Resana will take it from there" };
  }
  ctx.note("Filling the form");
  let report = await fillJob(form, job, ctx.adapters, classifier(task.product));
  let submit = findSubmit(form, ctx.adapters);
  for (let step = 0; step < STEPS && !submitIsFinal(submit, ctx); step += 1) {
    const next = findButton(form.root, ctx.adapters.next) ?? findButton(document, ctx.adapters.next);
    if (!next) break;
    if (report.requiredEmpty.length) break;
    press(next);
    await pause(500);
    const further = findJobForm(document, ctx.adapters);
    if (further && further.root !== form.root) {
      form = further;
      const more = await fillJob(form, job, ctx.adapters, classifier(task.product));
      report = { ...more, filled: [...report.filled, ...more.filled], skipped: [...report.skipped, ...more.skipped] };
    }
    submit = findButton(document, ctx.adapters.submit);
  }
  if (hasCaptcha(document)) {
    return { outcome: "attention", error_code: "captcha", error: "Solve the check on the page, then press publish; Resana records the result" };
  }
  const said = readOutcome(document, { url: location.href });
  if (said.state === "rejected") {
    return { outcome: "attention", error_code: "review_required", error: clip(said.message, 280) };
  }
  if (!report.confident && report.requiredEmpty.length) {
    return { outcome: "attention", error_code: "review_required", error: `Fill in: ${report.requiredEmpty.slice(0, 6).join(", ")}` };
  }
  if (!report.filled.some((item) => item.field === "title") || !report.filled.some((item) => item.field === "description")) {
    return { outcome: "attention", error_code: "review_required", error: "The title or the description could not be filled in" };
  }
  if (!submit) return { outcome: "attention", error_code: "review_required", error: "The form is filled in; the publish button was not found" };
  if (!ctx.autoSubmit || payload.auto_submit === false) {
    return { outcome: "attention", error_code: "review_required", error: "The form is filled in and ready; press publish when you are happy with it" };
  }
  const before = location.href;
  ctx.note("Publishing");
  await ask({ type: "task-phase", id: task.id, phase: "submitted", before, filled: report.filled.map((item) => item.field) });
  press(submit);
  return outcome(task, before, report);
}

function submitIsFinal(submit: HTMLElement | null, ctx: RunContext): boolean {
  if (!submit || !visible(submit)) return false;
  const next = findButton(document, ctx.adapters.next);
  return !next || next === submit || !visible(next);
}

async function applicants(task: Task, ctx: RunContext): Promise<TaskResult> {
  if (needsSignIn(document, ctx.adapters)) {
    return { outcome: "attention", error_code: "sign_in_required", error: `Sign in to ${ctx.adapters.providers[task.provider]?.name ?? task.provider} in this browser` };
  }
  ctx.note("Reading the applicants");
  const found = await until(() => {
    const people = extractApplicants(document, location.href);
    return people.length ? people : null;
  }, FIND_MS);
  const people = (found ?? []).slice(0, 200);
  if (people.some((person) => person.resume_url)) {
    ctx.note("Bringing the résumés");
    await attachResumes(people, task.product);
  }
  return { outcome: "done", result: { applicants: people, url: location.href, provider: task.provider } };
}

async function remove(task: Task, ctx: RunContext): Promise<TaskResult> {
  if (needsSignIn(document, ctx.adapters)) {
    return { outcome: "attention", error_code: "sign_in_required", error: `Sign in to ${ctx.adapters.providers[task.provider]?.name ?? task.provider} in this browser` };
  }
  const button = await until(() => findButton(document, ctx.adapters.remove), FIND_MS);
  if (!button) return { outcome: "attention", error_code: "page_unknown", error: "The button that closes this job was not found" };
  const before = location.href;
  await ask({ type: "task-phase", id: task.id, phase: "submitted", before });
  press(button);
  const confirm = await until(() => {
    const dialog = document.querySelector<HTMLElement>("[role='dialog'],[role='alertdialog'],dialog[open],.modal.show,.modal[open]");
    return dialog && visible(dialog) ? findButton(dialog, ctx.adapters.confirm) : null;
  }, 2500);
  if (confirm) press(confirm);
  return outcome(task, before, null);
}

function capture(task: Task): TaskResult {
  const provider = providerFor(location.hostname) ?? task.provider;
  const profile = extractProfile(document, provider, location.href);
  if (!profile) return { outcome: "failed", error_code: "no_profile", error: "No person was found on this page" };
  return { outcome: "done", result: { profile } };
}

function message(task: Task): TaskResult {
  const text = String(task.payload?.text ?? "");
  const box = findComposer(document);
  if (!text || !box) return { outcome: "attention", error_code: "page_unknown", error: "Open the conversation; Resana writes the message into it" };
  insertMessage(box, text);
  return { outcome: "attention", error_code: "review_required", error: "The message is written; read it and send it" };
}

function person(task: Task): TaskResult {
  const fields = (task.payload?.fields ?? {}) as Record<string, string>;
  const filled = fillPerson(document, fields);
  if (!filled.length) return { outcome: "attention", error_code: "page_unknown", error: "Open the form that asks for the person's details" };
  return { outcome: "attention", error_code: "review_required", error: `Filled ${filled.length} fields; check them and submit` };
}

export async function run(entry: Pick<RunningTask, "task" | "phase" | "before" | "filled">, ctx: RunContext): Promise<TaskResult> {
  const task = entry.task;
  if (providerFor(location.hostname, ctx.adapters) !== task.provider) {
    return { outcome: "failed", error_code: "wrong_site", error: "This page is not on the site the task is for", retryable: true };
  }
  if (entry.phase === "submitted") {
    const filled = (entry.filled ?? []).map((field) => ({ field, label: field, how: "" }));
    return outcome(task, entry.before ?? "", { filled, skipped: [] });
  }
  await ask({ type: "task-phase", id: task.id, phase: "working" });
  switch (task.kind) {
    case "publish_job":
      return publish(task, ctx);
    case "sync_applicants":
      return applicants(task, ctx);
    case "remove_job":
      return remove(task, ctx);
    case "capture_profile":
      return capture(task);
    case "send_message":
      return message(task);
    case "fill_form":
      return person(task);
  }
}
