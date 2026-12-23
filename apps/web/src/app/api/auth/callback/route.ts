import { type NextRequest, NextResponse } from "next/server";
import { safeReturnTo, signInPage } from "@/lib/return-to";
import { decodeClaims, exchange, OIDC_COOKIE, oidcConfig, writeTokens } from "@/lib/session-edge";

type Saved = { state: string; verifier: string; returnTo: string };

function read(raw: string | undefined): Saved | null {
  try {
    return raw ? (JSON.parse(raw) as Saved) : null;
  } catch {
    return null;
  }
}

export async function GET(request: NextRequest) {
  const cfg = oidcConfig();
  const saved = read(request.cookies.get(OIDC_COOKIE)?.value);
  const returnTo = safeReturnTo(saved?.returnTo);
  const code = request.nextUrl.searchParams.get("code");
  const state = request.nextUrl.searchParams.get("state");
  if (!saved || !code || state !== saved.state) {
    return NextResponse.redirect(new URL(signInPage(returnTo, "state"), cfg.publicUrl));
  }
  const tokens = await exchange({
    grant_type: "authorization_code",
    code,
    redirect_uri: `${cfg.publicUrl}/api/auth/callback`,
    code_verifier: saved.verifier,
    client_id: cfg.clientId,
  }).catch(() => null);
  if (!tokens) return NextResponse.redirect(new URL(signInPage(returnTo, "token"), cfg.publicUrl));
  const claims = decodeClaims(tokens.access_token);
  const orgs = Array.isArray(claims?.orgs) ? (claims.orgs as string[]) : [];
  const response = NextResponse.redirect(new URL(returnTo, cfg.publicUrl));
  writeTokens(response, tokens, orgs[0] ?? null);
  response.cookies.delete({ name: OIDC_COOKIE, path: "/api/auth" });
  return response;
}
