import { webcrypto } from "node:crypto";
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GET as callback } from "@/app/api/auth/callback/route";
import { GET as login } from "@/app/api/auth/login/route";
import { POST as logout } from "@/app/api/auth/logout/route";
import { checkProduction } from "@/lib/production";
import { localizedReturnTo, safeReturnTo } from "@/lib/return-to";
import proxy from "@/proxy";
import { OIDC_COOKIE, refreshIfNeeded, SESSION_COOKIE } from "@/lib/session-edge";

const go = (response: Response) => response.headers.get("location");
const core = (answer: () => Promise<Response>) => vi.stubGlobal("fetch", vi.fn(answer));
const down = () => Promise.reject(new TypeError("fetch failed"));

afterEach(() => vi.unstubAllGlobals());

describe("safeReturnTo", () => {
  it.each(["//evil.test", "/\\evil.test", "/\t/evil.test", "/\n/evil.test", "/\r/evil.test", "https://evil.test", "", null])("refuses %j", (bad) => {
    expect(safeReturnTo(bad)).toBe("/");
  });

  it("keeps a page of this site", () => {
    expect(safeReturnTo("/fa/jobs?x=1")).toBe("/fa/jobs?x=1");
  });
});

describe("while Core is down", () => {
  it("shows the sign-in page with a reason", async () => {
    core(down);
    expect(go(await login(new NextRequest("http://localhost:3000/api/auth/login?returnTo=/fa/jobs")))).toBe(
      "http://localhost:3000/fa/signin?error=unavailable&returnTo=%2Ffa%2Fjobs",
    );
    const cookie = `kadr_oidc=${encodeURIComponent(JSON.stringify({ state: "s", verifier: "v", returnTo: "/jobs" }))}`;
    const back = await callback(new NextRequest("http://localhost:3000/api/auth/callback?code=c&state=s", { headers: { cookie } }));
    expect(go(back)).toBe("http://localhost:3000/signin?error=token&returnTo=%2Fjobs");
  });

  it.each([
    [503, false],
    [429, false],
    [400, true],
  ])("after a refresh answered with %i, signed out is %s", async (status, signedOut) => {
    core(async () => new Response("{}", { status }));
    const session = await refreshIfNeeded(new NextRequest("http://localhost:3000/jobs", { headers: { cookie: "kadr_rt=r1" } }));
    const response = new Response() as never as Parameters<typeof session.apply>[0];
    const removed: string[] = [];
    Object.assign(response, { cookies: { delete: (name: string) => removed.push(name) } });
    session.apply(response);
    expect(removed.includes(SESSION_COOKIE)).toBe(signedOut);
  });
});

describe("signing out", () => {
  const leave = () => logout(new NextRequest("http://localhost:3000/api/auth/logout", { method: "POST", headers: { cookie: "kadr_at=a1; kadr_rt=r1; kadr_org=o1" } }));

  it("ends the refresh token at Core and takes every cookie away", async () => {
    core(async () => new Response(null));
    const response = await leave();
    const [url, init] = vi.mocked(fetch).mock.calls[0] ?? [];
    expect(String(url)).toMatch(/\/oauth\/revoke$/);
    expect(String(init?.body)).toBe("token=r1&token_type_hint=refresh_token");
    expect(new Headers(init?.headers).get("authorization")).toMatch(/^Basic /);
    for (const name of ["kadr_at", "kadr_rt", "kadr_org"]) {
      expect(response.headers.getSetCookie().find((cookie) => cookie.startsWith(`${name}=;`))).toContain("Path=/;");
    }
    expect(go(response)).toMatch(/\/oauth\/logout\?client_id=[^&]+&post_logout_redirect_uri=/);
  });

  it("works while Core is down", async () => {
    core(down);
    const response = await leave();
    expect(response.status).toBe(303);
    expect(response.headers.getSetCookie().some((cookie) => cookie.startsWith("kadr_rt=;"))).toBe(true);
  });
});

it("does not run in production with the development secret", () => {
  const live = { NODE_ENV: "production", WEB_PUBLIC_URL: "https://kadr.example" };
  expect(() => checkProduction(live)).toThrow("OIDC_CLIENT_SECRET");
  expect(() => checkProduction({ ...live, OIDC_CLIENT_SECRET: "kadr-web-dev-secret" })).toThrow("OIDC_CLIENT_SECRET");
  expect(() => checkProduction({ ...live, OIDC_CLIENT_SECRET: "k9".repeat(20) })).not.toThrow();
});

describe("Post-login destination after a language change", () => {
  it("retains filters and fragments while replacing just the locale", () => {
    const path = "/jobs?q=Support%20Lead&status=draft#details";
    expect(localizedReturnTo(path, "fa")).toBe("/fa" + path);
    expect(localizedReturnTo("/fa" + path, "en")).toBe(path);
    expect(localizedReturnTo("/en" + path, "fa")).toBe("/fa" + path);
    expect(localizedReturnTo("/factory", "fa")).toBe("/fa/factory");
    expect(localizedReturnTo(null, "fa")).toBe("/fa");
  });

  it("keeps the destination on this site", () => {
    expect(safeReturnTo("//own.invalid/path")).toBe("/");
    expect(localizedReturnTo("/fa//own.invalid/path", "en")).toBe("/");
    expect(localizedReturnTo("//outside.test/", "fa")).toBe("/fa");
  });
});

describe("the authorization request follows the local page language", () => {
  it.each([
    ["/fa?team=one", "fa"],
    ["/fa/jobs?q=role%20filter#details", "fa"],
    ["/jobs?q=role%20filter", "en"],
    ["/factory", "en"],
  ] as const)("retains %s locally and requests %s at Core", async (returnTo, locale) => {
    core(async () => new Response(null));
    vi.stubGlobal("crypto", webcrypto);
    const url = new URL("http://localhost:3000/api/auth/login");
    url.searchParams.set("returnTo", returnTo);
    const response = await login(new NextRequest(url));
    const authorize = new URL(go(response) ?? "");
    expect(response.headers.get("Referrer-Policy")).toBe("no-referrer");
    expect(authorize.searchParams.get("ui_locales")).toBe(locale);
    expect(authorize.searchParams.has("lang")).toBe(false);
    expect(authorize.searchParams.has("returnTo")).toBe(false);
    expect(JSON.parse(response.cookies.get(OIDC_COOKIE)?.value ?? "{}")).toMatchObject({ returnTo });
  });

  it("drops the server-component request marker and keeps the requested filters", async () => {
    const response = await proxy(new NextRequest("http://localhost:3000/fa/jobs?status=draft&_rsc=transient"));
    const retry = new URL(go(response) ?? "");
    expect(retry.pathname).toBe("/fa/signin");
    expect(retry.searchParams.get("returnTo")).toBe("/fa/jobs?status=draft");
  });
});
