import { validSegments } from "@/lib/route-segments";
import type { NextRequest } from "next/server";
import { copilotUrl } from "@/lib/copilot";
import { env } from "@/lib/env";
import { readSession } from "@/lib/session";

const ROUTES: { method: "GET" | "POST"; pattern: RegExp; target: (match: RegExpMatchArray) => string; timeout: number }[] = [
  { method: "POST", pattern: /^runs$/, target: () => "/platform/v1/copilot/runs", timeout: 20_000 },
  { method: "GET", pattern: /^runs\/([A-Za-z0-9_-]{1,64})$/, target: (match) => `/platform/v1/copilot/runs/${match[1]}`, timeout: 15_000 },
  { method: "POST", pattern: /^runs\/([A-Za-z0-9_-]{1,64})\/decisions$/, target: (match) => `/platform/v1/copilot/runs/${match[1]}/decisions`, timeout: 20_000 },
  { method: "POST", pattern: /^assist$/, target: () => "/platform/v1/ai/assist", timeout: 70_000 },
  { method: "POST", pattern: /^refine$/, target: () => "/platform/v1/ai/refine", timeout: 70_000 },
  { method: "POST", pattern: /^classify$/, target: () => "/platform/v1/ai/classify", timeout: 70_000 },
];
const LIMIT = 40_000;

function problem(status: number, title: string): Response {
  return new Response(JSON.stringify({ type: "about:blank", title, status }), {
    status,
    headers: { "Content-Type": "application/problem+json", "Cache-Control": "no-store" },
  });
}

function sameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return request.headers.get("sec-fetch-site") === "same-origin";
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

async function handle(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  if (!validSegments(path)) return problem(404, "Not found");
  const joined = path.join("/");
  let match: RegExpMatchArray | null = null;
  const route = ROUTES.find((candidate) => {
    if (candidate.method !== request.method) return false;
    match = joined.match(candidate.pattern);
    return match !== null;
  });
  if (!route || !match) return problem(404, "Not found");
  if (joined.startsWith("runs") && !copilotUrl()) return problem(404, "Not found");
  const { token, org } = await readSession();
  if (!token) return problem(401, "Sign in first");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: "application/json" };
  let body: string | undefined;
  if (request.method === "POST") {
    if (!sameOrigin(request)) return problem(403, "Cross-site request refused");
    if (!(request.headers.get("content-type") ?? "").startsWith("application/json")) return problem(415, "JSON only");
    body = await request.text();
    if (body.length > LIMIT) return problem(413, "Request too large");
    headers["Content-Type"] = "application/json";
  }
  if (org) headers["X-Resana-Org"] = org;
  try {
    const upstream = await fetch(`${env.platformUrl}${route.target(match)}`, {
      method: request.method,
      headers,
      ...(body === undefined ? {} : { body }),
      cache: "no-store",
      signal: AbortSignal.timeout(route.timeout),
    });
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: { "Content-Type": upstream.headers.get("content-type") ?? "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return problem(504, "Resana Core did not answer in time");
  }
}

export { handle as GET, handle as POST };
