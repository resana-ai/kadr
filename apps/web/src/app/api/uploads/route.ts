import { type NextRequest, NextResponse } from "next/server";
import { env } from "@/lib/env";
import { ORG_COOKIE, SESSION_COOKIE, oidcConfig } from "@/lib/session-edge";

const MAX_BYTES = 200 * 1024 * 1024;

function problem(status: number, title: string) {
  return NextResponse.json({ title, status }, { status, headers: { "content-type": "application/problem+json" } });
}

function allowedOrigins(): Set<string> {
  const origins = new Set<string>();
  for (const url of [env.platformUrl, oidcConfig().issuer]) {
    try {
      origins.add(new URL(url).origin);
    } catch {
      continue;
    }
  }
  return origins;
}

export async function POST(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return problem(401, "Sign in first");
  const name = decodeURIComponent(request.headers.get("x-upload-name") ?? "").slice(0, 255);
  const contentType = request.headers.get("content-type") ?? "application/octet-stream";
  const size = Number(request.headers.get("content-length") ?? 0);
  const purpose = request.nextUrl.searchParams.get("purpose") === "resume" ? "resume" : "import";
  if (!name || !size || !request.body) return problem(400, "A file is required");
  if (size > MAX_BYTES) return problem(413, "The file is too large");
  const headers = new Headers({ Authorization: `Bearer ${token}`, "Content-Type": "application/json" });
  const org = request.cookies.get(ORG_COOKIE)?.value;
  if (org) headers.set("X-Resana-Org", org);
  const ticketRes = await fetch(`${env.apiUrl}/v1/uploads`, {
    method: "POST",
    headers,
    body: JSON.stringify({ name, content_type: contentType, size, purpose }),
    cache: "no-store",
  });
  if (!ticketRes.ok) return new NextResponse(ticketRes.body, { status: ticketRes.status, headers: { "content-type": "application/problem+json" } });
  const ticket = (await ticketRes.json()) as { upload_id: string; upload_url: string };
  if (!allowedOrigins().has(new URL(ticket.upload_url).origin)) return problem(502, "Unexpected upload target");
  const put = await fetch(ticket.upload_url, {
    method: "PUT",
    headers: { "Content-Type": contentType, "Content-Length": String(size) },
    body: request.body,
    cache: "no-store",
    duplex: "half",
  } as RequestInit & { duplex: "half" });
  if (!put.ok) return problem(502, "The upload failed");
  return NextResponse.json({ upload_id: ticket.upload_id }, { status: 201 });
}
