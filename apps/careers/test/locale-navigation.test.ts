import { unstable_doesMiddlewareMatch } from "next/experimental/testing/server";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import proxy, { config } from "@/proxy";

describe("careers prefetch routing", () => {
  it.each(["/c/acme", "/c/acme/jobs/writer", "/c/acme/jobs/writer/apply"])("routes preloaded %s through the same locale as a direct visit", async (path) => {
    for (const prefix of ["", "/fa"]) {
      const url = new URL(prefix + path + "?city=Yazd", "http://localhost:3100").href;
      for (const [key, value] of [["next-router-prefetch", "1"], ["purpose", "prefetch"]] as const) {
        const headers = { [key]: value };
        expect(unstable_doesMiddlewareMatch({ config, url, headers })).toBe(true);
        const response = await proxy(new NextRequest(url, { headers }));
        expect(response.status).toBe(200);
        const destination = new URL(response.headers.get("x-middleware-rewrite") ?? url);
        expect(destination.pathname).toBe((prefix || "/en") + path);
        expect(destination.searchParams.get("city")).toBe("Yazd");
      }
    }
  });

  it.each(["/api/feed", "/a/abc", "/embed/jobs", "/_next/static/main.js", "/logo.svg", "/robots.txt", "/sitemap.xml"])("leaves %s outside locale handling", (url) => {
    expect(unstable_doesMiddlewareMatch({ config, url, headers: { purpose: "prefetch" } })).toBe(false);
  });
});
