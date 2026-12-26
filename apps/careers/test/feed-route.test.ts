import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GET } from "@/app/feeds/[company]/[file]/route";

const call = (path: string, headers: Record<string, string> = {}) => {
  const [, , company = "", file = ""] = new URL(`http://careers.test${path}`).pathname.split("/");
  return GET(new NextRequest(`http://careers.test${path}`, { headers }), { params: Promise.resolve({ company, file }) });
};

const upstream = (status: number, body: string | null, headers: Record<string, string> = {}) =>
  vi.fn(async () => new Response(body, { status, headers }));

afterEach(() => vi.unstubAllGlobals());

describe("the public job feed route", () => {
  it("hands the feed through with its caching headers and tells the API who read it", async () => {
    const fetcher = upstream(200, "<source/>", {
      "Content-Type": "application/xml; charset=utf-8",
      ETag: '"abc"',
      "Cache-Control": "public, max-age=300",
      "X-Feed-Jobs": "3",
      "Set-Cookie": "leak=1",
    });
    vi.stubGlobal("fetch", fetcher);
    const res = await call("/feeds/diginow/jobinja.xml", { "user-agent": "JobinjaBot/2.1", "x-forwarded-for": "203.0.113.9" });
    expect(res.status).toBe(200);
    expect(await res.text()).toBe("<source/>");
    expect(res.headers.get("content-type")).toBe("application/xml; charset=utf-8");
    expect(res.headers.get("etag")).toBe('"abc"');
    expect(res.headers.get("x-feed-jobs")).toBe("3");
    expect(res.headers.get("set-cookie")).toBeNull();
    expect(res.headers.get("x-content-type-options")).toBe("nosniff");
    const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/v1\/public\/sites\/diginow\/feeds\/jobinja\.xml$/);
    expect(init.headers).toMatchObject({ "X-Feed-Agent": "JobinjaBot/2.1", "X-Forwarded-For": "203.0.113.9" });
    expect(init.cache).toBe("no-store");
  });

  it("passes a conditional request on and returns 304 without a body", async () => {
    const fetcher = upstream(304, null, { ETag: '"abc"' });
    vi.stubGlobal("fetch", fetcher);
    const res = await call("/feeds/diginow/linkedin.xml?preview=true", { "if-none-match": '"abc"' });
    expect(res.status).toBe(304);
    expect(await res.text()).toBe("");
    const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/linkedin\.xml\?preview=true$/);
    expect(init.headers).toMatchObject({ "If-None-Match": '"abc"' });
  });

  it("never calls the API for a name that is not a feed", async () => {
    const fetcher = upstream(200, "x");
    vi.stubGlobal("fetch", fetcher);
    for (const path of ["/feeds/diginow/jobs.html", "/feeds/diginow/..%2Fsecret.xml", "/feeds/Digi_Now/jobs.rss", "/feeds/diginow/jobinja"]) {
      expect((await call(path)).status).toBe(404);
    }
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("answers 404 for an unknown feed and 502 when the API is down or failing", async () => {
    vi.stubGlobal("fetch", upstream(404, "{}"));
    expect((await call("/feeds/diginow/nope.xml")).status).toBe(404);
    vi.stubGlobal("fetch", upstream(500, "boom"));
    const failed = await call("/feeds/diginow/jobs.rss");
    expect(failed.status).toBe(502);
    expect(failed.headers.get("retry-after")).toBe("60");
    expect(await failed.text()).not.toContain("boom");
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("down"); }));
    expect((await call("/feeds/diginow/jobs.rss")).status).toBe(502);
  });
});
