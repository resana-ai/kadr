import { type NextRequest, NextResponse } from "next/server";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/session-edge";

const platform = () => (process.env.PLATFORM_INTERNAL_URL ?? process.env.OIDC_INTERNAL_URL ?? "http://localhost:8080").replace(/\/$/, "");

function auth(request: NextRequest): Headers | null {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return null;
  const headers = new Headers({ Authorization: `Bearer ${token}` });
  const org = request.cookies.get(ORG_COOKIE)?.value;
  if (org) headers.set("X-Resana-Org", org);
  return headers;
}

export async function GET(request: NextRequest) {
  const headers = auth(request);
  if (!headers) return NextResponse.json({ items: [], unread: 0 }, { status: 401 });
  const res = await fetch(`${platform()}/platform/v1/notifications?limit=20`, { headers, cache: "no-store" }).catch(() => null);
  if (!res?.ok) return NextResponse.json({ items: [], unread: 0, unavailable: true });
  return NextResponse.json(await res.json());
}

export async function POST(request: NextRequest) {
  const headers = auth(request);
  if (!headers) return new NextResponse(null, { status: 401 });
  await fetch(`${platform()}/platform/v1/notifications/read`, { method: "POST", headers }).catch(() => null);
  return new NextResponse(null, { status: 204 });
}
