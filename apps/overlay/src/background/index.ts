import { merged, providerFor } from "../shared/config";
import type { PairRequest, Push, Request, RunningTask, Settings, State, Uploaded } from "../shared/messages";
import type { Adapters, AssistAnswer, Me, Task, TaskResult, ToolOutcome } from "../shared/types";
import { ApiError, cleanCore, failure, request } from "./api";

const POLL = "poll";
const WATCH = "watch";
const MAX_RUNNING = 2;
const STALE_MS = 4 * 60 * 1000;
const DEFAULTS: Settings = { autoRun: true, autoSubmit: true };

interface Stored {
  core?: string;
  token?: string;
  me?: Me;
  remote?: Partial<Adapters>;
  etag?: string;
  settings?: Settings;
  pending?: PairRequest;
  tasks?: Task[];
}

const local = <K extends keyof Stored>(keys: K[]) => chrome.storage.local.get(keys) as Promise<Pick<Stored, K>>;
const save = (values: Partial<Stored>) => chrome.storage.local.set(values);

async function running(): Promise<Record<string, RunningTask>> {
  const stored = (await chrome.storage.session.get("running")) as { running?: Record<string, RunningTask> };
  return stored.running ?? {};
}

async function setRunning(update: (all: Record<string, RunningTask>) => void): Promise<Record<string, RunningTask>> {
  const all = await running();
  update(all);
  await chrome.storage.session.set({ running: all });
  return all;
}

async function held(): Promise<Record<string, string>> {
  const stored = (await chrome.storage.session.get("held")) as { held?: Record<string, string> };
  return stored.held ?? {};
}

async function hold(id: string, code: string | null): Promise<void> {
  const all = await held();
  if (code) all[id] = code;
  else delete all[id];
  await chrome.storage.session.set({ held: all });
}

async function session(): Promise<{ core: string; token: string } | null> {
  const { core, token } = await local(["core", "token"]);
  return core && token ? { core, token } : null;
}

async function adapters(): Promise<Adapters> {
  const { remote } = await local(["remote"]);
  return merged(remote ?? null);
}

async function badge(): Promise<void> {
  const { tasks, token } = await local(["tasks", "token"]);
  const count = tasks?.length ?? 0;
  await chrome.action.setBadgeBackgroundColor({ color: token ? "#6d5ae6" : "#b42318" });
  await chrome.action.setBadgeText({ text: !token ? "!" : count ? String(count) : "" });
}

async function forget(): Promise<void> {
  await chrome.storage.local.remove(["token", "me", "tasks", "etag", "remote"]);
  await chrome.storage.session.remove("running");
  await badge();
}

async function call<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const active = await session();
  if (!active) throw new ApiError("This browser is not connected to Resana", 401, "not_paired");
  try {
    const { data } = await request<T>(active.core, active.token, path, init);
    return data as T;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) await forget();
    throw error;
  }
}

const FILE_TYPES = new Set([
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/rtf",
  "text/rtf",
  "text/plain",
  "image/jpeg",
  "image/png",
  "image/webp",
]);
const FILE_LIMIT = 10 * 1024 * 1024;

function bytesOf(data: string): Uint8Array<ArrayBuffer> {
  const binary = atob(data);
  const out = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) out[index] = binary.charCodeAt(index);
  return out;
}

function fileName(response: Response, url: string, fallback: string): string {
  const header = response.headers.get("content-disposition") ?? "";
  const named = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header)?.[1];
  if (named) {
    try {
      return decodeURIComponent(named).slice(0, 200);
    } catch {
      return named.slice(0, 200);
    }
  }
  const last = new URL(url).pathname.split("/").filter(Boolean).pop() ?? "";
  return (/\.[a-z0-9]{2,5}$/i.test(last) ? last : fallback).slice(0, 200);
}

async function upload(message: Extract<Request, { type: "upload" }>): Promise<Uploaded> {
  let bytes: Uint8Array<ArrayBuffer>;
  let type = message.content_type.split(";")[0]?.trim().toLowerCase() ?? "";
  let name = message.name || "resume";
  if (message.data) {
    bytes = bytesOf(message.data);
  } else if (message.url) {
    const target = new URL(message.url);
    if (target.protocol !== "https:" || !providerFor(target.hostname, await adapters())) {
      throw new ApiError("That file is not on a site the companion works on", 400, "file_host");
    }
    const response = await fetch(target.href, { credentials: "include", cache: "no-store" });
    if (!response.ok) throw new ApiError(`The site answered ${response.status}`, response.status, "file_fetch");
    type = (response.headers.get("content-type") ?? "").split(";")[0]?.trim().toLowerCase() ?? "";
    name = fileName(response, target.href, name);
    bytes = new Uint8Array(await response.arrayBuffer());
  } else {
    throw new ApiError("No file was given", 400, "file_missing");
  }
  if (!FILE_TYPES.has(type)) throw new ApiError("Only PDF, Word, RTF, text or image résumés are taken", 415, "file_type");
  if (!bytes.length || bytes.length > FILE_LIMIT) throw new ApiError("Résumés up to 10 MB are taken", 413, "file_size");
  const ticket = await call<{ file_id: string; upload_url: string }>("/files", { body: { product: message.product, name, content_type: type, size: bytes.length } });
  const put = await fetch(ticket.upload_url, { method: "PUT", body: bytes, headers: { "Content-Type": type }, credentials: "omit", cache: "no-store" });
  if (!put.ok) throw new ApiError(`Resana did not take the file (${put.status})`, put.status, "file_upload");
  return { file_id: ticket.file_id, name, content_type: type };
}

async function refreshAdapters(): Promise<void> {
  const active = await session();
  if (!active) return;
  const { etag } = await local(["etag"]);
  const answer = await request<Partial<Adapters>>(active.core, active.token, "/adapters", { etag });
  if (answer.status === 200 && answer.data) await save({ remote: answer.data, etag: answer.etag ?? undefined });
}

async function pair(coreInput: string, code: string): Promise<State> {
  const core = cleanCore(coreInput);
  if (!core) throw new ApiError("That is not a Resana address", 400, "bad_address");
  const info = chrome.runtime.getManifest();
  const { data } = await request<Me & { token: string }>(core, null, "/pair", {
    body: { code, name: `${browserName()} on ${platformName()}`, browser: browserName(), version: info.version },
  });
  if (!data?.token) throw new ApiError("The connection did not work. Try again", 500);
  const { token, ...me } = data;
  await save({ core, token, me, pending: undefined });
  await chrome.storage.local.remove("pending");
  await refreshAdapters().catch(() => undefined);
  await poll();
  return state(null);
}

function browserName(): string {
  const agent = navigator.userAgent;
  if (/Edg\//.test(agent)) return "Edge";
  if (/Firefox\//.test(agent)) return "Firefox";
  if (/Chrome\//.test(agent)) return "Chrome";
  return "Browser";
}

function platformName(): string {
  const agent = navigator.userAgent;
  if (/Windows/.test(agent)) return "Windows";
  if (/Mac OS X/.test(agent)) return "macOS";
  if (/Android/.test(agent)) return "Android";
  if (/Linux/.test(agent)) return "Linux";
  return "this computer";
}

async function state(tab: chrome.tabs.Tab | null): Promise<State> {
  const stored = await local(["core", "token", "me", "tasks", "settings"]);
  const config = await adapters();
  const all = await running();
  const provider = tab?.url ? providerFor(new URL(tab.url).hostname, config) : null;
  const mine = Object.values(all).find((item) => item.tabId === tab?.id) ?? null;
  return {
    paired: Boolean(stored.token),
    core: stored.core ?? null,
    me: stored.me ?? null,
    adapters: config,
    tasks: (stored.tasks ?? []).filter((task) => !tab || !provider || task.provider === provider),
    running: mine,
    settings: { ...DEFAULTS, ...stored.settings },
  };
}

function entryUrl(task: Task, config: Adapters): string | null {
  const payload = task.payload ?? {};
  const given = typeof payload.url === "string" ? payload.url : null;
  const host = config.providers[task.provider]?.hosts[0];
  const safe = (url: string | null | undefined) => {
    if (!url) return null;
    try {
      return providerFor(new URL(url).hostname, config) === task.provider && url.startsWith("https://") ? url : null;
    } catch {
      return null;
    }
  };
  if (task.kind === "publish_job") return safe(given) ?? safe(config.sites?.[task.provider]?.post_job) ?? (host ? `https://${host}/` : null);
  if (task.kind === "sync_applicants") return safe(given) ?? safe(config.sites?.[task.provider]?.applicants);
  if (task.kind === "remove_job") return safe(given) ?? safe(config.sites?.[task.provider]?.manage_jobs);
  return safe(given);
}

async function start(task: Task, tabId?: number): Promise<void> {
  const config = await adapters();
  if (!config.providers[task.provider]) return;
  const full = await call<Task>(`/work/${task.id}/claim`, { method: "POST" });
  const url = entryUrl(full, config);
  if (tabId === undefined && !url) {
    await finish(full.id, {
      outcome: "attention",
      error_code: "page_unknown",
      error: `Open the page on ${config.providers[task.provider]?.name ?? task.provider} once so Resana can learn where it is`,
    });
    return;
  }
  let target = tabId;
  if (target === undefined && url) {
    const tab = await chrome.tabs.create({ url, active: false });
    target = tab.id;
  }
  if (target === undefined) return;
  const entry: RunningTask = { id: full.id, tabId: target, phase: "open", startedAt: Date.now(), task: full };
  await setRunning((all) => {
    all[full.id] = entry;
  });
  if (tabId !== undefined) await push(tabId, { type: "run-task", task: full, phase: "open" });
}

async function push(tabId: number, message: Push): Promise<void> {
  try {
    await chrome.tabs.sendMessage(tabId, message);
  } catch {
    return;
  }
}

async function finish(id: string, result: TaskResult): Promise<void> {
  const all = await running();
  const entry = all[id];
  await hold(id, result.outcome === "attention" ? (result.error_code ?? "attention") : null);
  try {
    await call(`/work/${id}/result`, { body: result });
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 409) throw error;
  } finally {
    await setRunning((items) => {
      delete items[id];
    });
  }
  const leave = result.outcome === "attention" && !["sign_in_required", "page_unknown"].includes(result.error_code ?? "");
  if (entry && !leave) {
    const tab = await chrome.tabs.get(entry.tabId).catch(() => null);
    if (tab && !tab.active) await chrome.tabs.remove(entry.tabId).catch(() => undefined);
  }
  await poll();
}

async function poll(): Promise<void> {
  const active = await session();
  if (!active) {
    await badge();
    return;
  }
  let work: { items: Task[] };
  try {
    work = await call<{ items: Task[] }>("/work");
  } catch {
    await badge();
    return;
  }
  await save({ tasks: work.items });
  await badge();
  const { settings } = await local(["settings"]);
  if (!{ ...DEFAULTS, ...settings }.autoRun) return;
  const all = await running();
  const waiting = await held();
  const busy = new Set(Object.values(all).map((item) => item.task.provider));
  let free = MAX_RUNNING - Object.keys(all).length;
  for (const task of work.items) {
    if (free <= 0) break;
    if (all[task.id] || busy.has(task.provider) || waiting[task.id] || task.attention) continue;
    busy.add(task.provider);
    free -= 1;
    await start(task).catch(() => undefined);
  }
}

async function watch(): Promise<void> {
  const all = await running();
  for (const entry of Object.values(all)) {
    if (Date.now() - entry.startedAt < STALE_MS) continue;
    const submitted = entry.phase === "submitted";
    await finish(entry.id, {
      outcome: "failed",
      error_code: submitted ? "unconfirmed" : "timeout",
      error: submitted ? "The form was sent but the site did not confirm it" : "The page took too long",
      retryable: !submitted,
    }).catch(() => undefined);
  }
}

async function handle(message: Request, sender: chrome.runtime.MessageSender): Promise<unknown> {
  const tab = sender.tab ?? null;
  switch (message.type) {
    case "state":
      return state(tab);
    case "ready": {
      if (tab?.id === undefined) return null;
      const entry = Object.values(await running()).find((item) => item.tabId === tab.id);
      if (!entry) return null;
      return { type: "run-task", task: entry.task, phase: entry.phase, before: entry.before, filled: entry.filled } satisfies Push;
    }
    case "poll":
      await poll();
      return state(tab);
    case "pair-request": {
      const core = cleanCore(message.core);
      if (!core || !/^[0-9-]{9,12}$/.test(message.code)) return { error: "That code is not valid" };
      await save({ pending: { core, code: message.code, origin: message.origin, at: Date.now() } });
      await chrome.runtime.openOptionsPage();
      return { ok: true };
    }
    case "pending-pair": {
      const { pending } = await local(["pending"]);
      return pending && Date.now() - pending.at < 10 * 60 * 1000 ? pending : null;
    }
    case "pair":
      return pair(message.core, message.code);
    case "unpair":
      await forget();
      return state(tab);
    case "settings": {
      const { settings } = await local(["settings"]);
      await save({ settings: { ...DEFAULTS, ...settings, ...message.settings } });
      return state(tab);
    }
    case "call":
      return call<ToolOutcome>("/call", { body: { tool: message.tool, arguments: message.arguments } });
    case "upload":
      return upload(message);
    case "assist":
      return call<AssistAnswer>("/assist", { body: message.body });
    case "learn": {
      await call("/sites", { body: { provider: message.provider, page: message.page, url: message.url } });
      await refreshAdapters().catch(() => undefined);
      return { ok: true };
    }
    case "run": {
      const { tasks } = await local(["tasks"]);
      const task = (tasks ?? []).find((item) => item.id === message.taskId);
      if (!task) return { error: "That task is no longer waiting" };
      await hold(task.id, null);
      await start(task, message.here ? tab?.id : undefined);
      return { ok: true };
    }
    case "settle": {
      await hold(message.taskId, null);
      await call<Task>(`/work/${message.taskId}/claim`, { method: "POST" });
      await call(`/work/${message.taskId}/result`, { body: message.result });
      await poll();
      return { ok: true };
    }
    case "resume": {
      const { tasks } = await local(["tasks"]);
      const waiting = await held();
      const all = await running();
      const next = (tasks ?? []).find(
        (task) => task.provider === message.provider && !all[task.id] && (waiting[task.id] ?? task.attention?.code) === "sign_in_required",
      );
      if (!next) return { ok: false };
      await hold(next.id, null);
      await start(next);
      return { ok: true };
    }
    case "open-options":
      await chrome.runtime.openOptionsPage();
      return { ok: true };
    case "task-phase":
      await setRunning((all) => {
        const entry = all[message.id];
        if (entry) {
          entry.phase = message.phase;
          entry.before = message.before ?? entry.before;
          entry.filled = message.filled ?? entry.filled;
          entry.startedAt = Date.now();
        }
      });
      return { ok: true };
    case "task-progress":
      await call(`/work/${message.id}/progress`, { body: { note: message.note } }).catch(() => undefined);
      return { ok: true };
    case "task-result":
      await finish(message.id, message.result);
      return { ok: true };
  }
}

chrome.runtime.onMessage.addListener((message: Request, sender, respond) => {
  handle(message, sender).then(respond, (error) => respond(failure(error)));
  return true;
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === POLL) void poll();
  if (alarm.name === WATCH) void watch();
});

chrome.tabs.onRemoved.addListener((tabId) => {
  void (async () => {
    const entry = Object.values(await running()).find((item) => item.tabId === tabId);
    if (!entry) return;
    const submitted = entry.phase === "submitted";
    await finish(entry.id, {
      outcome: "failed",
      error_code: submitted ? "unconfirmed" : "tab_closed",
      error: submitted ? "The tab was closed before the site confirmed" : "The tab was closed",
      retryable: !submitted,
    }).catch(() => undefined);
  })();
});

function schedule(): void {
  void chrome.alarms.create(POLL, { periodInMinutes: 0.5 });
  void chrome.alarms.create(WATCH, { periodInMinutes: 1 });
  void badge();
}

chrome.runtime.onInstalled.addListener((details) => {
  schedule();
  if (details.reason === "install") void chrome.runtime.openOptionsPage();
});
chrome.runtime.onStartup.addListener(schedule);
