import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

let token: string | null = "token-1";
vi.mock("server-only", () => ({}));
vi.mock("@/lib/session", () => ({ readSession: async () => ({ token, org: token ? "org_1" : null, user: null }) }));
vi.mock("@/lib/env", () => ({ env: { platformUrl: "https://core.example.com" } }));

import { DELETE, GET, POST } from "@/app/api/companion/[...path]/route";

const SITE = "https://kadr.example.com";
const DEVICE = "cdv_06H2HS0F89R5D26E11HFHNMXGG";

function call(method: "GET" | "POST" | "DELETE", path: string, headers: Record<string, string> = {}) {
  const request = new NextRequest(`${SITE}/api/companion/${path}`, {
    method,
    headers: { host: "kadr.example.com", ...(method === "GET" ? {} : { origin: SITE }), ...headers },
  });
  const handler = method === "GET" ? GET : method === "POST" ? POST : DELETE;
  return handler(request, { params: Promise.resolve({ path: path.split("/") }) });
}

describe("/api/companion/*", () => {
  let fetcher: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    token = "token-1";
    fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: "123-456-789" }), { status: 201, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetcher);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("starts a pairing on Core as the signed-in person, in their organisation", async () => {
    const response = await call("POST", "pairings");
    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ code: "123-456-789" });
    const [url, init] = fetcher.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("https://core.example.com/platform/v1/companion/pairings");
    expect(init.method).toBe("POST");
    expect(init.body).toBe("{}");
    expect(init.headers).toMatchObject({ Authorization: "Bearer token-1", "X-Resana-Org": "org_1" });
  });

  it("lists, reads and unpairs browsers, and reaches nothing else", async () => {
    fetcher.mockResolvedValueOnce(new Response(JSON.stringify({ items: [] }), { status: 200 }));
    fetcher.mockResolvedValueOnce(new Response(JSON.stringify({ devices: 0 }), { status: 200 }));
    fetcher.mockResolvedValueOnce(new Response(null, { status: 204 }));
    expect((await call("GET", "devices")).status).toBe(200);
    expect((await call("GET", "status")).status).toBe(200);
    expect((await call("DELETE", `devices/${DEVICE}`)).status).toBe(204);
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "https://core.example.com/platform/v1/companion/devices",
      "https://core.example.com/platform/v1/companion/status",
      `https://core.example.com/platform/v1/companion/devices/${DEVICE}`,
    ]);
    fetcher.mockClear();
    for (const [method, path] of [
      ["GET", "work"],
      ["POST", "tasks"],
      ["POST", "call"],
      ["DELETE", "devices/../tasks"],
      ["GET", "pairings"],
    ] as const) {
      expect((await call(method, path)).status).toBe(404);
    }
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("refuses another site and a missing session", async () => {
    expect((await call("POST", "pairings", { origin: "https://evil.example.net" })).status).toBe(403);
    expect((await call("DELETE", `devices/${DEVICE}`, { origin: "https://evil.example.net" })).status).toBe(403);
    token = null;
    expect((await call("GET", "devices")).status).toBe(401);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("says so when Core does not answer", async () => {
    fetcher.mockRejectedValueOnce(new Error("timeout"));
    expect((await call("GET", "devices")).status).toBe(504);
  });
});
