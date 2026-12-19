import type { Applicant, AssistAnswer, PageKind, ProductInfo, Profile, Task } from "../shared/types";
import css from "./panel.css";
import type { Locale, Strings } from "./strings";
import { fmt, strings } from "./strings";

export interface Option {
  id: string;
  title: string;
  hint?: string;
}

export interface Listing {
  status: "idle" | "loading" | "ready" | "failed";
  items: Option[];
  error?: string;
}

export interface Banner {
  tone: "good" | "warn" | "risk";
  text: string;
  link?: string;
}

export interface Model {
  locale: Locale;
  open: boolean;
  dock: "start" | "end";
  paired: boolean;
  site: string;
  page: PageKind;
  who: string;
  products: ProductInfo[];
  product: string | null;
  tasks: Task[];
  working: string | null;
  banner: Banner | null;
  listing: Listing;
  target: string;
  profile: Profile | null;
  read: { status: "idle" | "loading" | "ready" | "failed"; answer?: AssistAnswer };
  applicants: Applicant[];
  composer: boolean;
  draft: { status: "idle" | "loading" | "ready" | "failed"; text?: string };
}

export type Act =
  | "toggle"
  | "close"
  | "dock"
  | "dismiss"
  | "settings"
  | "run"
  | "product"
  | "target"
  | "post"
  | "read"
  | "add"
  | "import"
  | "fill"
  | "draft"
  | "insert";

const MARK =
  '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="6" stroke="currentColor" stroke-width="1.8"/><path d="M9 16V8h3.4a2.6 2.6 0 0 1 0 5.2H9m3.2 0L15 16" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const SWAP =
  '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 5h10M10 2l3 3-3 3M13 11H3M6 8l-3 3 3 3"/></svg>';
const SPARK =
  '<svg class="rs-spark" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 1l1.5 4.2L14 6.5l-4.5 1.3L8 12 6.5 7.8 2 6.5l4.5-1.3L8 1zm5 9l.6 1.6L15 12l-1.4.4L13 14l-.6-1.6L11 12l1.4-.4L13 10z"/></svg>';

export function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export const POSTS = new Set(["publish_job", "post_opening", "publish_ad"]);
export const PROFILES = new Set(["import_candidate", "import_talent", "refer_candidate"]);
export const APPLICANTS = new Set(["import_applicants", "import_applicant", "import_candidate"]);

export function productName(model: Model, id: string | null): string {
  const product = model.products.find((item) => item.id === id);
  return product ? (model.locale === "fa" ? product.name_fa : product.name) : (id ?? "Resana");
}

function tabs(model: Model, usable: ProductInfo[]): string {
  if (usable.length < 2) return "";
  return `<div class="rs-tabs" role="group">${usable
    .map(
      (product) =>
        `<button class="rs-tab" data-act="product" data-id="${esc(product.id)}" aria-pressed="${product.id === model.product}">${esc(productName(model, product.id))}</button>`,
    )
    .join("")}</div>`;
}

function listing(model: Model, t: Strings, label: string, act: Act): string {
  const list = model.listing;
  if (list.status === "loading") return `<p class="rs-row"><span class="rs-spin"></span>${esc(t.loading)}</p>`;
  if (list.status === "failed") return `<p class="rs-note rs-tone-risk">${esc(list.error ?? t.failed)}</p>`;
  if (list.status !== "ready") return "";
  if (!list.items.length) return `<p>${esc(t.noItems)}</p>`;
  return `<ul class="rs-list">${list.items
    .map(
      (item) =>
        `<li class="rs-item"><span><b>${esc(item.title)}</b>${item.hint ? `<small>${esc(item.hint)}</small>` : ""}</span><button class="rs-btn rs-primary" data-act="${act}" data-id="${esc(item.id)}">${esc(label)}</button></li>`,
    )
    .join("")}</ul>`;
}

function taskCards(model: Model, t: Strings): string {
  return model.tasks
    .map((task) => {
      const attention = task.attention
        ? `<p class="rs-note rs-tone-warn"><b>${esc(t.attention)}:</b> ${esc(task.attention.message)}</p>`
        : `<p>${esc(fmt(t.waitingBody, { product: productName(model, task.product) }))}</p>`;
      return `<div class="rs-card rs-task" data-product="${esc(task.product)}"><h3>${esc(task.title)}</h3>${attention}<button class="rs-btn rs-primary" data-act="run" data-id="${esc(task.id)}">${esc(t.doHere)}</button></div>`;
    })
    .join("");
}

function profileCard(model: Model, t: Strings, usable: ProductInfo[]): string {
  const profile = model.profile;
  if (!profile) return "";
  const chips = profile.skills.slice(0, 8).map((skill) => `<span class="rs-chip">${esc(skill)}</span>`).join("");
  const read = model.read;
  let ai = `<button class="rs-btn rs-aibtn" data-act="read">${SPARK}${esc(t.aiReadBtn)}</button>`;
  if (read.status === "loading") ai = `<p class="rs-row"><span class="rs-spin"></span>${esc(t.loading)}</p>`;
  if (read.status === "failed") ai = `<p class="rs-note rs-tone-warn">${esc(t.aiOff)}</p><button class="rs-btn" data-act="read">${esc(t.again)}</button>`;
  if (read.status === "ready" && read.answer) {
    ai = `<p><b>${esc(read.answer.headline)}</b></p><ul class="rs-points">${read.answer.points
      .map((point) => `<li data-tone="${esc(point.tone)}">${esc(point.text)}</li>`)
      .join("")}</ul>`;
  }
  const add = usable.length
    ? `<div class="rs-card" data-product="${esc(model.product ?? "")}"><h3>${esc(t.addTo)} ${tabs(model, usable) || esc(productName(model, model.product))}</h3>${listing(model, t, model.product === "moaref" ? t.refer : t.add, "add")}</div>`
    : "";
  return `<div class="rs-card"><h3>${esc(profile.name)}</h3><p>${esc(profile.headline ?? "")}${profile.location ? ` · ${esc(profile.location)}` : ""}</p>${chips ? `<div class="rs-chips">${chips}</div>` : ""}</div>
<div class="rs-card rs-ai"><h3>${SPARK}${esc(t.aiRead)}</h3>${ai}</div>${add}`;
}

function body(model: Model, t: Strings): string {
  if (!model.paired) {
    return `<div class="rs-card"><h3>${esc(t.notPaired)}</h3><p>${esc(t.notPairedBody)}</p><button class="rs-btn rs-primary" data-act="settings">${esc(t.openSettings)}</button></div>`;
  }
  const parts: string[] = [];
  if (model.working) parts.push(`<div class="rs-card rs-ai"><h3><span class="rs-spin"></span>${esc(t.working)}</h3><p>${esc(model.working)}</p></div>`);
  if (model.banner) {
    const link = model.banner.link ? ` <a href="${esc(model.banner.link)}" target="_blank" rel="noreferrer">${esc(model.banner.link)}</a>` : "";
    parts.push(`<div class="rs-note rs-tone-${model.banner.tone}" role="status">${esc(model.banner.text)}${link}</div>`);
  }
  parts.push(taskCards(model, t));
  const has = (tool: string) => model.products.filter((product) => product.tools.includes(tool));
  if (model.page === "post_job") {
    const usable = model.products.filter((product) => product.tools.some((tool) => POSTS.has(tool)));
    if (usable.length) {
      parts.push(
        `<div class="rs-card" data-product="${esc(model.product ?? "")}"><h3>${esc(t.postTitle)}</h3><p>${esc(t.postBody)}</p>${tabs(model, usable)}${listing(model, t, t.postBtn, "post")}</div>`,
      );
    }
  }
  if (model.page === "profile") {
    parts.push(profileCard(model, t, model.products.filter((product) => product.tools.some((tool) => PROFILES.has(tool)))));
  }
  if (model.page === "applicants" && model.applicants.length) {
    const usable = model.products.filter((product) => product.tools.some((tool) => APPLICANTS.has(tool)));
    parts.push(
      `<div class="rs-card" data-product="${esc(model.product ?? "")}"><h3>${esc(fmt(t.applicantsTitle, { count: model.applicants.length }))}</h3><p>${esc(fmt(t.applicantsBody, { site: model.site }))}</p>${tabs(model, usable)}${usable.length ? listing(model, t, t.importBtn, "import") : ""}</div>`,
    );
  }
  if (model.page === "person_form" && has("get_new_hire_form").length) {
    parts.push(`<div class="rs-card" data-product="pazira"><h3>${esc(t.personTitle)}</h3><p>${esc(t.personBody)}</p>${listing(model, t, t.fill, "fill")}</div>`);
  }
  if (model.composer) {
    const draft = model.draft;
    let inner = `<button class="rs-btn rs-aibtn" data-act="draft">${SPARK}${esc(t.draftBtn)}</button>`;
    if (draft.status === "loading") inner = `<p class="rs-row"><span class="rs-spin"></span>${esc(t.loading)}</p>`;
    if (draft.status === "failed") inner = `<p class="rs-note rs-tone-warn">${esc(t.aiOff)}</p><button class="rs-btn" data-act="draft">${esc(t.again)}</button>`;
    if (draft.status === "ready" && draft.text) {
      inner = `<div class="rs-draft">${esc(draft.text)}</div><div class="rs-row"><button class="rs-btn rs-primary" data-act="insert">${esc(t.insert)}</button><button class="rs-btn" data-act="draft">${esc(t.again)}</button></div>`;
    }
    parts.push(`<div class="rs-card rs-ai"><h3>${SPARK}${esc(t.draftTitle)}</h3>${inner}</div>`);
  }
  return parts.join("");
}

export class Panel {
  private readonly host: HTMLElement;
  private readonly root: ShadowRoot;
  private readonly box: HTMLElement;

  constructor(doc: Document, onAct: (act: Act, id: string | null) => void) {
    this.host = doc.createElement("div");
    this.host.setAttribute("data-resana-overlay", "");
    this.root = this.host.attachShadow({ mode: "open" });
    const style = doc.createElement("style");
    style.textContent = css;
    this.box = doc.createElement("div");
    this.box.className = "rs";
    this.root.append(style, this.box);
    this.box.addEventListener("click", (event) => {
      const target = (event.target as Element | null)?.closest<HTMLElement>("[data-act]");
      if (!target || (target as HTMLButtonElement).disabled) return;
      event.preventDefault();
      onAct(target.dataset.act as Act, target.dataset.id ?? null);
    });
    this.box.addEventListener("change", (event) => {
      const target = event.target as HTMLSelectElement | null;
      if (target?.dataset.act === "target") onAct("target", target.value);
    });
    this.box.addEventListener("keydown", (event) => {
      if (event.key === "Escape") onAct("close", null);
    });
    (doc.body ?? doc.documentElement).append(this.host);
  }

  render(model: Model): void {
    const t = strings(model.locale);
    const count = model.tasks.length;
    this.box.dir = model.locale === "fa" ? "rtl" : "ltr";
    this.box.lang = model.locale;
    this.box.dataset.open = String(model.open);
    this.box.dataset.dock = model.dock;
    this.box.dataset.busy = String(Boolean(model.working));
    this.box.dataset.product = model.product ?? "";
    this.box.innerHTML = `<section class="rs-panel" role="dialog" aria-label="${esc(t.title)}">
<header class="rs-head">${MARK}<strong>${esc(t.title)}</strong><span class="rs-site">${esc(model.site)}</span><button class="rs-x" data-act="dock" aria-label="${esc(t.move)}">${SWAP}</button><button class="rs-x" data-act="close" aria-label="${esc(t.close)}">×</button></header>
<div class="rs-body">${body(model, t)}</div>
${model.who ? `<footer class="rs-foot">${esc(model.who)}</footer>` : ""}
</section>
${model.banner && !model.open ? `<div class="rs-toast rs-tone-${model.banner.tone}" role="status"><span>${esc(model.banner.text)}</span><button data-act="dismiss" aria-label="${esc(t.close)}">×</button></div>` : ""}
<button class="rs-launch" data-act="toggle" aria-label="${esc(t.open)}" aria-expanded="${model.open}">${MARK}${count ? `<span class="rs-count">${count}</span>` : ""}</button>`;
  }

  remove(): void {
    this.host.remove();
  }
}
