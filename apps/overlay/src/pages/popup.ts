import type { Failure, Request, State } from "../shared/messages";
import { isFailure } from "../shared/messages";

const app = document.getElementById("app") as HTMLElement;

function esc(value: unknown): string {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char] ?? char);
}

async function ask<T>(request: Request): Promise<T> {
  const answer = (await chrome.runtime.sendMessage(request)) as T | Failure;
  if (isFailure(answer)) throw new Error(answer.error);
  return answer;
}

async function render(fresh: boolean): Promise<void> {
  const state = await ask<State>({ type: fresh ? "poll" : "state" });
  (document.getElementById("who") as HTMLElement).textContent = state.me ? state.me.org.name : "";
  if (!state.paired) {
    app.innerHTML = `<section class="card"><h2>Not connected yet</h2><p>Open Settings → Browser companion in a Resana product, or Browser companion in your Resana account, and press “Connect this browser”.</p><button class="primary" id="options">Open settings</button></section>`;
  } else {
    const tasks = state.tasks
      .map((task) => {
        const site = state.adapters.providers[task.provider]?.name ?? task.provider;
        const wait = task.attention ? ` · needs you: ${task.attention.message}` : "";
        return `<li><b>${esc(task.title)}</b><small>${esc(site)}${esc(wait)}</small></li>`;
      })
      .join("");
    app.innerHTML = `<section class="card"><h2>${state.tasks.length ? `${state.tasks.length} waiting` : "Nothing is waiting"}</h2>${tasks ? `<ul class="tasks">${tasks}</ul>` : "<p>Work that Resana queues for this browser shows up here.</p>"}</section>
<div class="row"><button class="primary" id="panel">Open Resana on this page</button><button id="refresh">Check now</button><button id="options">Settings</button></div>`;
  }
  document.getElementById("options")?.addEventListener("click", () => void chrome.runtime.openOptionsPage());
  document.getElementById("refresh")?.addEventListener("click", () => void render(true));
  document.getElementById("panel")?.addEventListener("click", async () => {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab?.id !== undefined) await chrome.tabs.sendMessage(tab.id, { type: "open-panel" }).catch(() => undefined);
    window.close();
  });
}

void render(true);
