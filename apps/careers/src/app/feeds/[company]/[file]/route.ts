import type { NextRequest } from "next/server";
import { env } from "@/lib/env";

const FILE = /^[a-z0-9][a-z0-9-]{0,39}\.(xml|json|rss)$/;
const COMPANY = /^[a-z0-9][a-z0-9-]{0,79}$/;
const PASSED = ["content-type", "etag", "last-modified", "cache-control", "x-feed-jobs"];

export async function GET(request: NextRequest, { params }: { params: Promise<{ company: string; file: string }> }) {
  const { company, file } = await params;
  if (!COMPANY.test(company) || !FILE.test(file)) return new Response("Not found", { status: 404 });
  const preview = request.nextUrl.searchParams.get("preview") === "true" ? "?preview=true" : "";
  const forwardedFor = request.headers.get("x-forwarded-for") ?? "";
  const condition = request.headers.get("if-none-match") ?? "";
  let upstream: Response;
  try {
    upstream = await fetch(`${env.apiUrl}/v1/public/sites/${company}/feeds/${file}${preview}`, {
      headers: {
        "X-Feed-Agent": (request.headers.get("user-agent") ?? "").slice(0, 200),
        ...(forwardedFor ? { "X-Forwarded-For": forwardedFor } : {}),
        ...(condition ? { "If-None-Match": condition } : {}),
      },
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
  } catch {
    return new Response("Feed unavailable", { status: 502, headers: { "Retry-After": "60" } });
  }
  if (upstream.status === 404) return new Response("Not found", { status: 404 });
  if (upstream.status !== 200 && upstream.status !== 304) {
    return new Response("Feed unavailable", { status: 502, headers: { "Retry-After": "60" } });
  }
  const headers = new Headers({ "X-Content-Type-Options": "nosniff", "Access-Control-Allow-Origin": "*" });
  for (const name of PASSED) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(upstream.status === 304 ? null : upstream.body, { status: upstream.status, headers });
}
