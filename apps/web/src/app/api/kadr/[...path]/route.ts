import { validSegments } from "@/lib/route-segments";
import { type NextRequest, NextResponse } from "next/server";
import { env } from "@/lib/env";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/session-edge";

const FORWARD = ["content-type", "accept", "if-match", "idempotency-key", "accept-language", "last-event-id"];
const BACK = ["content-type", "etag", "idempotent-replayed", "retry-after", "ratelimit-limit", "ratelimit-remaining", "ratelimit-reset", "content-disposition", "cache-control"];

async function forward(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  if (path[0] !== "v1" || !validSegments(path)) {
    return NextResponse.json({ title: "Not found", status: 404 }, { status: 404 });
  }
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) {
    return NextResponse.json(
      { type: "https://kadr.resana.ai/problems/unauthenticated", title: "Sign in first", status: 401, code: "KADR_UNAUTHENTICATED" },
      { status: 401, headers: { "content-type": "application/problem+json" } },
    );
  }
  const target = new URL(`${env.apiUrl}/${path.map(encodeURIComponent).join("/")}`);
  target.search = request.nextUrl.search;
  const headers = new Headers({ Authorization: `Bearer ${token}` });
  const org = request.cookies.get(ORG_COOKIE)?.value;
  if (org) headers.set("X-Resana-Org", org);
  for (const name of FORWARD) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const forwardedFor = request.headers.get("x-forwarded-for");
  if (forwardedFor) headers.set("x-forwarded-for", forwardedFor);
  const hasBody = !["GET", "HEAD"].includes(request.method);
  const upstream = await fetch(target, {
    method: request.method,
    headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    cache: "no-store",
    redirect: "manual",
  });
  const out = new Headers();
  for (const name of BACK) {
    const value = upstream.headers.get(name);
    if (value) out.set(name, value);
  }
  if (out.get("content-type")?.includes("text/event-stream")) {
    out.set("cache-control", "no-cache, no-transform");
    out.set("x-accel-buffering", "no");
  }
  return new NextResponse(upstream.body, { status: upstream.status, headers: out });
}

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
