import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

let token: string | null = "token-1";
vi.mock("server-only", () => ({}));
vi.mock("@/lib/session", () => ({ readSession: async () => ({ token, org: token ? "org_1" : null, user: null }) }));
vi.mock("@/lib/env", () => ({ env: { platformUrl: "https://core.example.com" } }));

import { GET, POST } from "@/app/api/copilot/[...path]/route";

const SITE = "https://kadr.example.com";

function call(method: "GET" | "POST", path: string, init: { body?: string; headers?: Record<string, string> } = {}) {
  const request = new NextRequest(`${SITE}/api/copilot/${path}`, {
    method,
    headers: {
      host: "kadr.example.com",
      ...(method === "POST" ? { origin: SITE, "content-type": "application/json" } : {}),
      ...init.headers,
    },
    ...(init.body === undefined ? {} : { body: init.body }),
  });
  return (method === "GET" ? GET : POST)(request, { params: Promise.resolve({ path: path.split("/") }) });
}

describe("/api/copilot/*", () => {
  let fetcher: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    token = "token-1";
    vi.stubEnv("RESANA_COPILOT_URL", "https://core.example.com/copilot");
    fetcher = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "cop_1", status: "running" }), { status: 202, headers: { "Content-Type": "application/json" } }),
    );
    vi.stubGlobal("fetch", fetcher);
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("starts a run on Core as the signed-in person, in their organisation", async () => {
    const response = await call("POST", "runs", { body: JSON.stringify({ goal: "Who is waiting?", locale: "en" }) });
    expect(response.status).toBe(202);
    expect(await response.json()).toEqual({ id: "cop_1", status: "running" });
    const [url, init] = fetcher.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://core.example.com/platform/v1/copilot/runs");
    expect(init.headers).toMatchObject({ Authorization: "Bearer token-1", "X-Resana-Org": "org_1", "Content-Type": "application/json" });
  });

  it("reaches the run, its decisions and the two AI routes, and nothing else", async () => {
    await call("GET", "runs/cop_1");
    await call("POST", "runs/cop_1/decisions", { body: "{}" });
    await call("POST", "assist", { body: "{}" });
    await call("POST", "classify", { body: "{}" });
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "https://core.example.com/platform/v1/copilot/runs/cop_1",
      "https://core.example.com/platform/v1/copilot/runs/cop_1/decisions",
      "https://core.example.com/platform/v1/ai/assist",
      "https://core.example.com/platform/v1/ai/classify",
    ]);
    fetcher.mockClear();
    for (const [method, path] of [
      ["GET", "runs"],
      ["GET", "assist"],
      ["POST", "settings"],
      ["POST", "runs/..%2Fsettings/decisions"],
    ] as const) {
      expect((await call(method, path, method === "POST" ? { body: "{}" } : {})).status).toBe(404);
    }
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("refuses another site, a missing session, a non-JSON body and an oversized one", async () => {
    expect((await call("POST", "runs", { body: "{}", headers: { origin: "https://evil.example.net" } })).status).toBe(403);
    expect((await call("POST", "assist", { body: "x=1", headers: { "content-type": "text/plain" } })).status).toBe(415);
    expect((await call("POST", "assist", { body: JSON.stringify({ pad: "x".repeat(41_000) }) })).status).toBe(413);
    token = null;
    expect((await call("POST", "assist", { body: "{}" })).status).toBe(401);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("still improves a text when the Copilot address is not set", async () => {
    vi.stubEnv("RESANA_COPILOT_URL", "");
    for (const path of ["refine", "assist", "classify"]) await call("POST", path, { body: "{}" });
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "https://core.example.com/platform/v1/ai/refine",
      "https://core.example.com/platform/v1/ai/assist",
      "https://core.example.com/platform/v1/ai/classify",
    ]);
  });

  it("is not there when Kadr runs on its own, and answers 504 when Core does not", async () => {
    fetcher.mockRejectedValue(new DOMException("timed out", "TimeoutError"));
    expect((await call("POST", "assist", { body: "{}" })).status).toBe(504);
    vi.stubEnv("RESANA_COPILOT_URL", "");
    expect((await call("POST", "runs", { body: "{}" })).status).toBe(404);
  });
});
