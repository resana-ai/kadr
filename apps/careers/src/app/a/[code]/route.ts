import { randomUUID } from "node:crypto";
import type { NextRequest } from "next/server";
import { env } from "@/lib/env";

export async function GET(request: NextRequest, { params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const visitor = request.cookies.get("kv")?.value ?? randomUUID();
  const forwardedFor = request.headers.get("x-forwarded-for") ?? "";
  let target = `${env.publicUrl}/`;
  if (/^[\w-]{3,40}$/.test(code)) {
    try {
      const res = await fetch(`${env.apiUrl}/v1/public/tracking/${encodeURIComponent(code)}/click`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...(forwardedFor ? { "X-Forwarded-For": forwardedFor } : {}) },
        body: JSON.stringify({ visitor }),
        cache: "no-store",
      });
      if (res.ok) target = ((await res.json()) as { redirect: string }).redirect;
    } catch {
      target = `${env.publicUrl}/`;
    }
  }
  const response = Response.redirect(target, 302);
  const headers = new Headers(response.headers);
  headers.append("Set-Cookie", `kv=${visitor}; Path=/a/; Max-Age=2592000; HttpOnly; SameSite=Lax`);
  headers.set("Referrer-Policy", "no-referrer");
  return new Response(null, { status: 302, headers });
}
