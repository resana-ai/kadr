import createMiddleware from "next-intl/middleware";
import { NextRequest, type NextResponse } from "next/server";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);
const apiUrl = (process.env.KADR_API_INTERNAL_URL ?? "http://localhost:8000").replace(/\/$/, "");
const primaryHosts = new Set(
  (process.env.CAREERS_PRIMARY_HOSTS ?? "localhost:3100,localhost,127.0.0.1:3100")
    .split(",")
    .map((host) => host.trim().toLowerCase())
    .filter(Boolean),
);
const hostCache = new Map<string, { slug: string | null; until: number }>();
const HOST_TTL_MS = 5 * 60 * 1000;

function policy(nonce: string): string {
  const dev = process.env.NODE_ENV === "development";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: https:",
    "font-src 'self'",
    "connect-src 'self'",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

async function siteForHost(host: string): Promise<string | null> {
  const cached = hostCache.get(host);
  if (cached && cached.until > Date.now()) return cached.slug;
  let slug: string | null = null;
  try {
    const res = await fetch(`${apiUrl}/v1/public/hosts/${encodeURIComponent(host)}`, {
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(3000),
    });
    if (res.ok) slug = ((await res.json()) as { slug: string }).slug;
  } catch {
    return cached?.slug ?? null;
  }
  hostCache.set(host, { slug, until: Date.now() + HOST_TTL_MS });
  return slug;
}

function tenantPath(pathname: string, slug: string): string | null {
  const match = /^(\/fa)?(\/.*)?$/.exec(pathname);
  const prefix = match?.[1] ?? "";
  const rest = match?.[2] ?? "/";
  if (rest.startsWith("/c/") || rest.startsWith("/p") || rest.startsWith("/a/")) return null;
  if (rest === "/" || rest === "") return `${prefix}/c/${slug}`;
  if (rest.startsWith("/jobs")) return `${prefix}/c/${slug}${rest}`;
  return null;
}

export default async function proxy(request: NextRequest): Promise<NextResponse> {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const csp = policy(nonce);
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", csp);

  const url = request.nextUrl.clone();
  const host = (request.headers.get("x-forwarded-host") ?? request.headers.get("host") ?? "").toLowerCase();
  if (host && !primaryHosts.has(host)) {
    const slug = await siteForHost(host.replace(/:\d+$/, ""));
    const target = slug ? tenantPath(url.pathname, slug) : null;
    if (target) url.pathname = target;
    headers.set("x-careers-host", host);
  }

  const forwarded = new NextRequest(url, { headers, method: request.method });
  const response = intl(forwarded);
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!api|a/|embed/|sitemap|robots|_next|_vercel|.*\\..*).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
