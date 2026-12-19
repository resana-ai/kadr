import { extractApplicants, looksLikeApplicants } from "../engine/applicants";
import { findComposer, insertMessage } from "../engine/compose";
import { discover, isEmpty } from "../engine/fields";
import { findJobForm, findSubmit, readOutcome } from "../engine/job";
import { fillPerson, looksLikePersonForm } from "../engine/person";
import { extractProfile, looksLikeProfile } from "../engine/profile";
import { providerFor } from "../shared/config";
import type { Push, State } from "../shared/messages";
import { clip } from "../shared/text";
import type { AssistAnswer, PageKind, Profile, Task, TaskResult, ToolOutcome } from "../shared/types";
import { ask, tell } from "./bus";
import type { Act, Model, Option } from "./panel";
import { APPLICANTS, Panel, POSTS, PROFILES, productName } from "./panel";
import { attachResumes } from "./resumes";
import { run } from "./runner";
import type { Locale } from "./strings";
import { fmt, strings } from "./strings";

const WATCH_KEY = "resana:watch";
const WATCH_MS = 30 * 60 * 1000;

let state: State | null = null;
let panel: Panel | null = null;
let provider: string | null = null;
let lastUrl = location.href;
let busy = false;
let learned = false;

const model: Model = {
  locale: "en",
  open: false,
  dock: "end",
  paired: false,
  site: location.hostname.replace(/^www\./, ""),
  page: "unknown",
  who: "",
  products: [],
  product: null,
  tasks: [],
  working: null,
  banner: null,
  listing: { status: "idle", items: [] },
  target: "",
  profile: null,
  read: { status: "idle" },
  applicants: [],
  composer: false,
  draft: { status: "idle" },
};

function paint(): void {
  if (!panel) panel = new Panel(document, act);
  panel.render(model);
}

function usable(): string[] {
  const has = (tool: (name: string) => boolean) => model.products.filter((product) => product.tools.some(tool)).map((product) => product.id);
  if (model.page === "post_job") return has((name) => POSTS.has(name));
  if (model.page === "profile") return has((name) => PROFILES.has(name));
  if (model.page === "applicants") return has((name) => APPLICANTS.has(name));
  if (model.page === "person_form") return has((name) => name === "get_new_hire_form");
  return [];
}

function apply(next: State): void {
  state = next;
  model.paired = next.paired;
  model.products = next.me?.products ?? [];
  model.tasks = provider ? next.tasks : [];
  model.who = next.me ? `${next.me.org.name} · ${next.me.user.name}` : "";
  const wanted = next.me?.user.locale ?? chrome.i18n?.getUILanguage?.() ?? "en";
  model.locale = (wanted.toLowerCase().startsWith("fa") ? "fa" : "en") as Locale;
  if (provider) model.site = next.adapters.providers[provider]?.[model.locale === "fa" ? "name_fa" : "name"] ?? model.site;
}

function detect(): PageKind {
  if (!state) return "unknown";
  const url = location.href;
  if (provider === "x") return looksLikeProfile(document, provider, url) ? "profile" : "unknown";
  if (provider && findJobForm(document, state.adapters)) return "post_job";
  if (provider && looksLikeApplicants(document, url)) return "applicants";
  if (looksLikeProfile(document, provider ?? "web", url)) return "profile";
  if (looksLikePersonForm(document)) return "person_form";
  return "unknown";
}

function look(): void {
  if (!state || busy) return;
  const page = detect();
  const changed = page !== model.page || location.href !== lastUrl;
  lastUrl = location.href;
  model.page = page;
  model.composer = Boolean(provider && state.adapters.providers[provider]?.messages && findComposer(document));
  if (page === "profile" && (provider !== "x" || model.open)) model.profile = extractProfile(document, provider ?? "web", location.href);
  else model.profile = null;
  model.applicants = page === "applicants" ? extractApplicants(document, location.href) : [];
  if (changed) {
    model.read = { status: "idle" };
    model.draft = { status: "idle" };
    model.listing = { status: "idle", items: [] };
    const choices = usable();
    model.product = choices.includes(model.product ?? "") ? model.product : (choices[0] ?? null);
  }
  if (provider && page === "post_job" && state.paired && !learned && !state.adapters.sites?.[provider]?.post_job && location.protocol === "https:") {
    learned = true;
    tell({ type: "learn", provider, page: "post_job", url: location.href.split("#")[0] ?? location.href });
  }
  if (shouldShow()) {
    paint();
    if (model.open && model.listing.status === "idle") void load();
  }
}

function shouldShow(): boolean {
  return Boolean(panel) || Boolean(provider) || model.open;
}

function options(data: unknown): Option[] {
  const root = (data ?? {}) as Record<string, unknown>;
  const list = Array.isArray(data)
    ? data
    : ((["items", "jobs", "pools", "hires", "openings", "results", "new_hires"].map((key) => root[key]).find(Array.isArray) as unknown[]) ?? []);
  const found: Option[] = [];
  for (const raw of list) {
    const item = (raw ?? {}) as Record<string, unknown>;
    const id = item.id ?? item.job_id ?? item.pool_id ?? item.hire_id ?? item.opening_id ?? item.new_hire_id;
    const title = item.title ?? item.name ?? item.role_title ?? item.role;
    const branch = item.branch && typeof item.branch === "object" ? (item.branch as Record<string, unknown>).name : item.branch;
    const hint = [item.city, item.department, item.branch_name, branch, item.start_date]
      .filter((value): value is string => typeof value === "string" && value.length > 0)
      .join(" · ");
    if (id && title) found.push({ id: String(id), title: String(title), ...(hint ? { hint } : {}) });
    if (found.length >= 40) break;
  }
  return found;
}

const LISTS: Record<string, [string, Record<string, unknown>]> = {
  kadr: ["kadr.list_open_roles", {}],
  ahanroba: ["ahanroba.list_pools", {}],
  moaref: ["moaref.list_referable_jobs", {}],
  fori: ["fori.list_branch_openings", {}],
  niroo: ["niroo.list_hires", {}],
  pazira: ["pazira.list_new_hires", {}],
};

class AwaitingApproval extends Error {}

class NeedsPerson extends Error {
  constructor(readonly url: string | undefined) {
    super("requires_human");
  }
}

function personUrl(data: unknown): string | undefined {
  const root = (data ?? {}) as Record<string, unknown>;
  const url = root.confirm_url ?? root.review_url ?? root.console_url ?? root.url;
  return typeof url === "string" && /^https?:\/\//.test(url) ? url : undefined;
}

function explain(error: unknown, product: string | null): void {
  const t = strings(model.locale);
  if (error instanceof AwaitingApproval) note("good", fmt(t.approval, { product: productName(model, product) }));
  else if (error instanceof NeedsPerson) note("warn", fmt(t.needsPerson, { product: productName(model, product) }), error.url);
  else note("risk", `${t.failed}: ${(error as Error).message}`);
}

async function tool(name: string, args: Record<string, unknown>): Promise<unknown> {
  const outcome = await ask<ToolOutcome>({ type: "call", tool: name, arguments: args });
  if (outcome.status === "pending_approval") throw new AwaitingApproval(outcome.approval_id ?? name);
  if (outcome.status === "requires_human") throw new NeedsPerson(personUrl(outcome.data));
  if (outcome.status !== "ok") throw new Error(reason(outcome.data) ?? `Resana answered “${outcome.status}”`);
  return outcome.data;
}

function reason(data: unknown): string | undefined {
  const said = typeof data === "string" ? data : ((data ?? {}) as { error?: unknown; detail?: unknown }).error ?? ((data ?? {}) as { detail?: unknown }).detail;
  if (typeof said !== "string" || !said.trim()) return undefined;
  return said
    .trim()
    .replace(/^Error executing tool [\w.-]+:\s*/, "")
    .replace(/^[a-z][a-z_-]*:\s+/, "")
    .slice(0, 300);
}

async function load(): Promise<void> {
  const product = model.product;
  const spec = product ? LISTS[product] : undefined;
  if (!spec) return;
  model.listing = { status: "loading", items: [] };
  paint();
  try {
    model.listing = { status: "ready", items: options(await tool(spec[0], spec[1])) };
  } catch (error) {
    model.listing = { status: "failed", items: [], error: (error as Error).message };
  }
  if (model.product === product) paint();
}

const PANEL_WIDTH = 420;

function clear(targets: (Element | null | undefined)[]): void {
  const width = window.innerWidth;
  let right = 0;
  let left = 0;
  for (const target of targets) {
    if (!target) continue;
    const rect = target.getBoundingClientRect();
    right += Math.max(0, Math.min(rect.right, width) - Math.max(rect.left, width - PANEL_WIDTH));
    left += Math.max(0, Math.min(rect.right, PANEL_WIDTH) - Math.max(rect.left, 0));
  }
  if (right === left) return;
  const side = right < left ? "right" : "left";
  const endIsRight = model.locale !== "fa";
  model.dock = (side === "right") === endIsRight ? "end" : "start";
  if (Math.min(right, left) > 0) model.open = false;
}

function note(tone: "good" | "warn" | "risk", text: string, link?: string): void {
  model.banner = { tone, text, link };
  model.working = null;
  model.open = true;
  paint();
}

function person(profile: Profile): Record<string, unknown> {
  return {
    name: profile.name,
    headline: profile.headline,
    location: profile.location,
    summary: profile.summary,
    emails: profile.emails,
    phones: profile.phones,
    links: [...new Set([profile.source.url, ...profile.links])],
    skills: profile.skills,
    experience: profile.experience,
  };
}

async function add(target: string): Promise<void> {
  const profile = model.profile;
  const product = model.product;
  if (!profile || !product) return;
  const t = strings(model.locale);
  model.working = `${t.addTo} ${product}`;
  paint();
  try {
    let data: unknown;
    if (product === "kadr") data = await tool("kadr.import_candidate", { profile: person(profile), source: profile.source, job_id: target });
    else if (product === "ahanroba") data = await tool("ahanroba.import_talent", { profile: person(profile), source: profile.source, pool_id: target });
    else if (product === "niroo") {
      data = await tool("niroo.import_candidate", {
        hire_id: target,
        candidate: { name: profile.name, email: profile.emails[0], phone: profile.phones[0], profile_url: profile.source.url, note: profile.headline },
        source: profile.source,
      });
    } else if (product === "moaref") {
      data = await tool("moaref.refer_candidate", {
        job_id: target,
        name: profile.name,
        email: profile.emails[0],
        phone: profile.phones[0],
        profile_url: profile.source.url,
        note: profile.headline,
      });
    } else {
      throw new Error(`${product} cannot take a profile`);
    }
    const made = (data ?? {}) as { created?: boolean; url?: string; status?: string };
    if (made.status === "link_to_send") note("good", t.referLink, made.url);
    else note("good", made.created === false ? t.already : t.added, made.url);
  } catch (error) {
    explain(error, product);
  }
}

async function bring(target: string): Promise<void> {
  const product = model.product;
  if (!product || !provider) return;
  const t = strings(model.locale);
  model.working = t.kinds.sync_applicants;
  paint();
  try {
    let created = 0;
    let known = 0;
    let missing = 0;
    if (product === "kadr") {
      const people = model.applicants.map((applicant) => ({ ...applicant }));
      await attachResumes(people, "kadr");
      const data = (await tool("kadr.import_applicants", { job_id: target, provider, applicants: people, url: location.href })) as {
        created?: number;
        updated?: number;
        skipped?: number;
      };
      created = data.created ?? 0;
      known = data.updated ?? 0;
      missing = data.skipped ?? 0;
    } else {
      for (const applicant of model.applicants) {
        if (product === "fori" && !applicant.phone) {
          missing += 1;
          continue;
        }
        const source = { provider, url: applicant.profile_url ?? location.href };
        const data = (
          product === "fori"
            ? await tool("fori.import_applicant", { opening_id: target, applicant, source })
            : await tool("niroo.import_candidate", { hire_id: target, candidate: applicant, source })
        ) as { created?: boolean };
        if (data.created === false) known += 1;
        else created += 1;
      }
    }
    note(created || known ? "good" : "warn", fmt(missing ? t.importedSome : t.imported, { created, known, missing }));
  } catch (error) {
    explain(error, product);
  }
}

function publicationIds(answer: unknown): string[] {
  const root = (answer ?? {}) as Record<string, unknown>;
  const list = (["publications", "items", "postings"].map((key) => root[key]).find(Array.isArray) as unknown[] | undefined) ?? [];
  const ids = list
    .map((item) => {
      const row = (item ?? {}) as Record<string, unknown>;
      return row.publication_id ?? row.id;
    })
    .filter((id): id is string => typeof id === "string");
  const single = root.publication_id ?? root.posting_id;
  return typeof single === "string" ? [...ids, single] : ids;
}

async function post(target: string): Promise<void> {
  const product = model.product;
  if (!product || !provider) return;
  const t = strings(model.locale);
  model.working = t.kinds.publish_job;
  model.banner = null;
  paint();
  try {
    const channels = [{ channel: provider, mode: "companion" }];
    const answer =
      product === "kadr"
        ? await tool("kadr.publish_job", { job_id: target, channels })
        : product === "fori"
          ? await tool("fori.post_opening", { opening_id: target, channels })
          : await tool(`${product}.publish_ad`, { hire_id: target, channels });
    const refs = publicationIds(answer);
    let queued: Task | undefined;
    for (let round = 0; round < 10 && !queued; round += 1) {
      if (round) await new Promise((done) => setTimeout(done, 900));
      const next = await ask<State>({ type: "poll" });
      apply(next);
      queued = next.tasks.find(
        (task) => task.kind === "publish_job" && task.product === product && task.provider === provider && (!refs.length || refs.includes(task.ref ?? "")),
      );
    }
    if (!queued) {
      note("warn", t.waiting);
      return;
    }
    await ask({ type: "run", taskId: queued.id, here: true });
  } catch (error) {
    explain(error, product);
  }
}

async function fill(target: string): Promise<void> {
  const t = strings(model.locale);
  try {
    const data = (await tool("pazira.get_new_hire_form", { new_hire_id: target })) as { fields?: Record<string, string>; withheld?: string[] };
    const withheld = new Set(data.withheld ?? []);
    const fields = Object.fromEntries(Object.entries(data.fields ?? {}).filter(([key]) => !withheld.has(key)));
    const filled = fillPerson(document, fields);
    const done = fmt(t.filled, { count: filled.length });
    note(filled.length ? "good" : "warn", withheld.size ? `${done} ${fmt(t.withheld, { count: withheld.size })}` : done);
  } catch (error) {
    explain(error, "pazira");
  }
}

async function read(): Promise<void> {
  const profile = model.profile;
  if (!profile) return;
  model.read = { status: "loading" };
  paint();
  try {
    const answer = await ask<AssistAnswer>({
      type: "assist",
      body: {
        product: model.product && model.product !== "pazira" ? model.product : "kadr",
        surface: "overlay.profile",
        task: "summarize",
        locale: model.locale,
        title: profile.name,
        context: { ...person(profile), source: profile.source.provider },
        instruction: "Say what this person does, how senior they are and what kind of role they would fit. Only use what is given.",
      },
    });
    model.read = answer.source === "rules" ? { status: "failed" } : { status: "ready", answer };
  } catch {
    model.read = { status: "failed" };
  }
  paint();
}

async function draft(): Promise<void> {
  model.draft = { status: "loading" };
  paint();
  try {
    const profile = model.profile ?? extractProfile(document, provider ?? "web", location.href);
    const answer = await ask<AssistAnswer>({
      type: "assist",
      body: {
        product: "kadr",
        surface: "overlay.message",
        task: "draft",
        locale: model.locale,
        title: profile?.name ?? document.title,
        context: profile ? person(profile) : { page: clip(document.title, 200) },
        instruction: "Write a short, warm first message from a recruiter to this person. No invented facts, no salary, under 90 words.",
      },
    });
    model.draft = answer.draft && answer.source !== "rules" ? { status: "ready", text: answer.draft } : { status: "failed" };
  } catch {
    model.draft = { status: "failed" };
  }
  paint();
}

function act(kind: Act, id: string | null): void {
  switch (kind) {
    case "toggle":
      model.open = !model.open;
      if (provider === "x") look();
      paint();
      if (model.open && model.listing.status === "idle") void load();
      return;
    case "close":
      model.open = false;
      paint();
      return;
    case "dock":
      model.dock = model.dock === "end" ? "start" : "end";
      void chrome.storage.local.set({ dock: model.dock });
      paint();
      return;
    case "dismiss":
      model.banner = null;
      paint();
      return;
    case "settings":
      tell({ type: "open-options" });
      return;
    case "product":
      model.product = id;
      model.listing = { status: "idle", items: [] };
      paint();
      void load();
      return;
    case "run":
      if (id) void ask({ type: "run", taskId: id, here: true }).catch((error: Error) => note("risk", error.message));
      return;
    case "post":
      if (id) void post(id);
      return;
    case "add":
      if (id) void add(id);
      return;
    case "import":
      if (id) void bring(id);
      return;
    case "fill":
      if (id) void fill(id);
      return;
    case "read":
      void read();
      return;
    case "draft":
      void draft();
      return;
    case "insert": {
      const box = findComposer(document);
      if (box && model.draft.text) insertMessage(box, model.draft.text);
      return;
    }
    case "target":
      model.target = id ?? "";
      return;
  }
}

function remember(task: Task, before: string): void {
  try {
    sessionStorage.setItem(WATCH_KEY, JSON.stringify({ id: task.id, product: task.product, before, at: Date.now() }));
  } catch {
    return;
  }
}

function watched(): { id: string; product: string; before: string; at: number } | null {
  try {
    const raw = sessionStorage.getItem(WATCH_KEY);
    const value = raw ? (JSON.parse(raw) as { id: string; product: string; before: string; at: number }) : null;
    if (value && Date.now() - value.at < WATCH_MS) return value;
    sessionStorage.removeItem(WATCH_KEY);
  } catch {
    return null;
  }
  return null;
}

function watch(): void {
  const mark = watched();
  if (!mark || !state) return;
  const seen = readOutcome(document, { url: mark.before });
  if (seen.state !== "published") return;
  sessionStorage.removeItem(WATCH_KEY);
  const t = strings(model.locale);
  tell({ type: "settle", taskId: mark.id, result: { outcome: "done", result: { url: seen.url, message: clip(seen.message, 200), by: "person" } } });
  note("good", fmt(t.posted, { product: mark.product }), seen.url);
}

async function execute(push: Extract<Push, { type: "run-task" }>): Promise<void> {
  if (!state || busy) return;
  busy = true;
  const t = strings(model.locale);
  model.working = push.task.title;
  model.banner = null;
  model.open = true;
  paint();
  let result: TaskResult;
  try {
    result = await run(
      { task: push.task, phase: push.phase, before: push.before, filled: push.filled },
      {
        adapters: state.adapters,
        autoSubmit: state.settings.autoSubmit,
        note: (text) => {
          model.working = `${push.task.title} · ${text}`;
          paint();
          tell({ type: "task-progress", id: push.task.id, note: text });
        },
      },
    );
  } catch (error) {
    result = { outcome: "failed", error_code: "overlay_error", error: clip((error as Error).message ?? "error", 300), retryable: push.phase !== "submitted" };
  }
  busy = false;
  await ask({ type: "task-result", id: push.task.id, result }).catch(() => undefined);
  if (result.outcome === "done") {
    const url = typeof result.result?.url === "string" ? result.result.url : undefined;
    note("good", push.task.kind === "publish_job" ? fmt(t.posted, { product: push.task.product }) : t.done, url);
  } else if (result.outcome === "attention") {
    if (push.task.kind === "publish_job" || push.task.kind === "remove_job") remember(push.task, location.href);
    note("warn", `${t.attention}: ${result.error ?? ""}`);
    const form = findJobForm(document, state.adapters);
    const empty = form ? discover(form.root).filter((control) => control.required && isEmpty(control)).map((control) => control.el) : [];
    clear([form ? findSubmit(form, state.adapters) : document.querySelector("button[type='submit']"), ...empty]);
    paint();
  } else {
    note("risk", `${t.failed}: ${result.error ?? ""}`);
  }
  const next = await ask<State>({ type: "state" }).catch(() => null);
  if (next) apply(next);
  paint();
}

function bridge(): void {
  const marked = () => Boolean(document.querySelector('meta[name="resana-companion"]'));
  const hello = async () => {
    let paired = Boolean(state?.paired);
    try {
      paired = (await ask<State>({ type: "state" })).paired;
    } catch {
      paired = Boolean(state?.paired);
    }
    window.postMessage({ source: "resana-overlay", type: "hello", paired, version: chrome.runtime.getManifest().version }, location.origin);
  };
  window.addEventListener("message", (event) => {
    if (event.source !== window || event.origin !== location.origin) return;
    const data = event.data as { source?: string; type?: string; core?: string; code?: string } | null;
    if (!data || data.source !== "resana-web" || !marked()) return;
    if (data.type === "ping") void hello();
    if (data.type === "nudge") tell({ type: "poll" });
    if (data.type === "pair" && typeof data.core === "string" && typeof data.code === "string") {
      tell({ type: "pair-request", core: data.core, code: data.code, origin: location.origin });
    }
  });
  if (marked()) void hello();
}

function show(): void {
  model.open = true;
  look();
  paint();
  if (model.listing.status === "idle") void load();
}

async function boot(): Promise<void> {
  let wanted = false;
  chrome.runtime.onMessage.addListener((message: Push) => {
    if (message.type === "run-task") void execute(message);
    if (message.type === "open-panel") {
      if (state) show();
      else wanted = true;
    }
    if (message.type === "refresh") void ask<State>({ type: "state" }).then((next) => (apply(next), look()));
    return undefined;
  });
  try {
    apply(await ask<State>({ type: "state" }));
  } catch {
    return;
  }
  if (!state) return;
  provider = providerFor(location.hostname, state.adapters);
  const saved = (await chrome.storage.local.get("dock")) as { dock?: "start" | "end" };
  if (saved.dock === "start" || saved.dock === "end") model.dock = saved.dock;
  bridge();
  const pending = await ask<Push | null>({ type: "ready" }).catch(() => null);
  if (wanted) show();
  if (!provider && !pending) return;
  look();
  watch();
  const signedOut = document.querySelector("input[type='password']") !== null;
  if (provider && !pending && !signedOut && state.tasks.some((task) => task.attention?.code === "sign_in_required")) {
    tell({ type: "resume", provider });
  }
  let timer: ReturnType<typeof setTimeout> | undefined;
  new MutationObserver(() => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      look();
      watch();
    }, 400);
  }).observe(document.documentElement, { childList: true, subtree: true });
  if (pending?.type === "run-task") void execute(pending);
}

void boot();
