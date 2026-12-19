import type { Failure, PairRequest, Request, State } from "../shared/messages";
import { isFailure } from "../shared/messages";

const app = document.getElementById("app") as HTMLElement;
let message: { tone: "good" | "warn" | "risk"; text: string } | null = null;

function esc(value: unknown): string {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char] ?? char);
}

async function ask<T>(request: Request): Promise<T> {
  const answer = (await chrome.runtime.sendMessage(request)) as T | Failure;
  if (isFailure(answer)) throw new Error(answer.error);
  return answer;
}

function note(): string {
  return message ? `<p class="note ${message.tone}" role="status">${esc(message.text)}</p>` : "";
}

function paired(state: State): string {
  const me = state.me;
  return `<section class="card"><h1>This browser is connected</h1><p>Resana can post jobs, read applicants and capture profiles through this browser on sites that Resana cannot reach on its own.</p>
<dl class="kv"><dt>Company</dt><dd>${esc(me?.org.name)}</dd><dt>Person</dt><dd>${esc(me?.user.name)}</dd><dt>Resana</dt><dd>${esc(state.core)}</dd><dt>Products</dt><dd>${esc(me?.products.map((product) => product.name).join(", ") || "none yet")}</dd></dl></section>
<section class="card"><h2>How it works here</h2>
<label class="switch"><input type="checkbox" id="auto-run" ${state.settings.autoRun ? "checked" : ""}><span>Do queued work on its own<small>When a product queues a post or an import, a background tab opens, does it and closes.</small></span></label>
<label class="switch"><input type="checkbox" id="auto-submit" ${state.settings.autoSubmit ? "checked" : ""}><span>Publish without stopping<small>Off: the form is filled in and waits for you to press publish.</small></span></label></section>
<section class="card"><h2>Disconnect</h2><p>This browser can no longer work for Resana. Disconnect it in Resana too if the computer is no longer yours.</p><button class="danger" id="unpair">Disconnect this browser</button></section>`;
}

function request(pending: PairRequest): string {
  return `<section class="card"><h1>Connect this browser?</h1><p>A page asked to connect this browser to Resana. Only continue if you just pressed “Connect this browser” yourself.</p>
<dl class="kv"><dt>Asked by</dt><dd>${esc(pending.origin)}</dd><dt>Resana</dt><dd>${esc(pending.core)}</dd></dl>
<p></p><div class="row"><button class="primary" id="accept">Connect</button><button id="decline">Not now</button></div></section>`;
}

function manual(state: State): string {
  return `<section class="card"><h1>Connect this browser</h1><p>In any Resana product open Settings → Browser companion, or in your Resana account open Browser companion, and press “Connect this browser”. Or enter the address and the code shown there.</p>
<form id="pair"><div class="field"><label for="core">Resana address</label><input type="url" id="core" placeholder="https://resana.example" value="${esc(state.core ?? "")}" required></div>
<div class="field"><label for="code">Code</label><input type="text" id="code" inputmode="numeric" placeholder="123-456-789" autocomplete="off" required></div>
<button class="primary" type="submit">Connect</button></form></section>`;
}

async function render(): Promise<void> {
  const state = await ask<State>({ type: "state" });
  const pending = state.paired ? null : await ask<PairRequest | null>({ type: "pending-pair" });
  (document.getElementById("version") as HTMLElement).textContent = `v${chrome.runtime.getManifest().version}`;
  app.innerHTML = note() + (state.paired ? paired(state) : pending ? request(pending) + manual(state) : manual(state));

  const pairWith = async (core: string, code: string) => {
    try {
      await ask<State>({ type: "pair", core, code });
      message = { tone: "good", text: "Connected. You can close this tab." };
    } catch (error) {
      message = { tone: "risk", text: (error as Error).message };
    }
    await render();
  };
  document.getElementById("accept")?.addEventListener("click", () => pending && void pairWith(pending.core, pending.code));
  document.getElementById("decline")?.addEventListener("click", async () => {
    await chrome.storage.local.remove("pending");
    message = null;
    await render();
  });
  document.getElementById("pair")?.addEventListener("submit", (event) => {
    event.preventDefault();
    void pairWith((document.getElementById("core") as HTMLInputElement).value, (document.getElementById("code") as HTMLInputElement).value);
  });
  document.getElementById("unpair")?.addEventListener("click", async () => {
    await ask({ type: "unpair" });
    message = { tone: "warn", text: "Disconnected." };
    await render();
  });
  for (const [id, key] of [
    ["auto-run", "autoRun"],
    ["auto-submit", "autoSubmit"],
  ] as const) {
    document.getElementById(id)?.addEventListener("change", (event) => {
      void ask({ type: "settings", settings: { [key]: (event.target as HTMLInputElement).checked } });
    });
  }
}

chrome.storage.onChanged.addListener((changes) => {
  if (changes.pending || changes.token) void render();
});
void render();
