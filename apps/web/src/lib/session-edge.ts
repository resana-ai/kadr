import type { NextRequest, NextResponse } from "next/server";
import { endRenewal, shareRenewal } from "./renewal";

export const SESSION_COOKIE = "kadr_at";
export const REFRESH_COOKIE = "kadr_rt";
export const ORG_COOKIE = "kadr_org";
export const OIDC_COOKIE = "kadr_oidc";

export const KADR_SCOPES = [
  "openid",
  "profile",
  "email",
  "offline_access",
  "kadr.jobs:read",
  "kadr.jobs:write",
  "kadr.publications:write",
  "kadr.applications:read",
  "kadr.applications:write",
  "kadr.candidates:read",
  "kadr.candidates:write",
  "kadr.interviews:read",
  "kadr.interviews:write",
  "kadr.offers:read",
  "kadr.offers:write",
  "kadr.reports:read",
  "kadr.settings:read",
  "kadr.settings:write",
  "kadr.referrals:write",
  "kadr.transfers:write",
  "kadr.handoffs:read",
  "kadr.privacy:write",
  "core.ai:use",
  "core.agents:write",
  "core.approvals:write",
].join(" ");

export interface TokenSet {
  access_token: string;
  refresh_token?: string;
  id_token?: string;
  expires_in?: number;
}

export function oidcConfig() {
  const issuer = (process.env.OIDC_ISSUER ?? "http://localhost:8080").replace(/\/$/, "");
  return {
    issuer,
    internal: (process.env.OIDC_INTERNAL_URL ?? issuer).replace(/\/$/, ""),
    clientId: process.env.OIDC_CLIENT_ID ?? "kadr-web",
    clientSecret: process.env.OIDC_CLIENT_SECRET ?? "kadr-web-dev-secret",
    publicUrl: (process.env.WEB_PUBLIC_URL ?? "http://localhost:3000").replace(/\/$/, ""),
    secure: (process.env.COOKIE_SECURE ?? "false") === "true",
  };
}

export function decodeClaims(token: string | undefined | null): Record<string, unknown> | null {
  if (!token) return null;
  const part = token.split(".")[1];
  if (!part) return null;
  try {
    const json = atob(part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "="));
    return JSON.parse(new TextDecoder().decode(Uint8Array.from(json, (c) => c.charCodeAt(0)))) as Record<string, unknown>;
  } catch {
    return null;
  }
}

export function isFresh(token: string | undefined | null, skewSeconds = 30): boolean {
  const claims = decodeClaims(token);
  const exp = typeof claims?.exp === "number" ? claims.exp : 0;
  return exp * 1000 > Date.now() + skewSeconds * 1000;
}

export async function exchange(body: Record<string, string>): Promise<TokenSet | null> {
  const cfg = oidcConfig();
  const res = await fetch(`${cfg.internal}/oauth/token`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Authorization: `Basic ${btoa(`${cfg.clientId}:${cfg.clientSecret}`)}`,
    },
    body: new URLSearchParams(body),
    signal: AbortSignal.timeout(10_000),
    cache: "no-store",
  });
  if (res.status >= 500 || res.status === 429) throw new Error(`Core answered ${res.status}`);
  if (!res.ok) return null;
  return (await res.json()) as TokenSet;
}

export async function revoke(refresh: string): Promise<void> {
  await endRenewal(refresh).catch(() => undefined);
  const cfg = oidcConfig();
  await fetch(`${cfg.internal}/oauth/revoke`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Authorization: `Basic ${btoa(`${cfg.clientId}:${cfg.clientSecret}`)}`,
    },
    body: new URLSearchParams({ token: refresh, token_type_hint: "refresh_token" }),
    cache: "no-store",
    signal: AbortSignal.timeout(3_000),
  }).catch(() => undefined);
}

export async function coreAnswers(): Promise<boolean> {
  return fetch(`${oidcConfig().internal}/.well-known/openid-configuration`, {
    cache: "no-store",
    signal: AbortSignal.timeout(5_000),
  }).then(
    (res) => res.ok,
    () => false,
  );
}

export function writeTokens(response: NextResponse, tokens: TokenSet, org?: string | null) {
  const cfg = oidcConfig();
  const base = { httpOnly: true, secure: cfg.secure, sameSite: "lax" as const, path: "/" };
  response.cookies.set(SESSION_COOKIE, tokens.access_token, { ...base, maxAge: tokens.expires_in ?? 3600 });
  if (tokens.refresh_token) {
    response.cookies.set(REFRESH_COOKIE, tokens.refresh_token, { ...base, maxAge: 60 * 60 * 24 * 14 });
  }
  if (org) response.cookies.set(ORG_COOKIE, org, { ...base, maxAge: 60 * 60 * 24 * 365 });
}

export function clearSession(response: NextResponse) {
  for (const name of [SESSION_COOKIE, REFRESH_COOKIE, OIDC_COOKIE]) response.cookies.delete(name);
}

export async function refreshIfNeeded(request: NextRequest): Promise<{
  token: string | null;
  changed: boolean;
  unavailable?: boolean;
  apply: (response: NextResponse) => void;
}> {
  const current = request.cookies.get(SESSION_COOKIE)?.value ?? null;
  if (current && isFresh(current)) return { token: current, changed: false, apply: () => undefined };
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (!refresh) return { token: null, changed: false, apply: (res) => clearSession(res) };
  const tokens = await shareRenewal(refresh, () =>
    exchange({ grant_type: "refresh_token", refresh_token: refresh }),
  ).catch(() => undefined);
  if (tokens === undefined) return { token: null, changed: false, unavailable: true, apply: () => undefined };
  if (!tokens) return { token: null, changed: false, apply: (res) => clearSession(res) };
  return { token: tokens.access_token, changed: true, apply: (res) => writeTokens(res, tokens) };
}
