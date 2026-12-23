import { type NextRequest, NextResponse } from "next/server";
import { safeReturnTo, signInLocale, signInPage } from "@/lib/return-to";
import { coreAnswers, KADR_SCOPES, OIDC_COOKIE, oidcConfig } from "@/lib/session-edge";

function base64url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export async function GET(request: NextRequest) {
  const cfg = oidcConfig();
  const returnTo = safeReturnTo(request.nextUrl.searchParams.get("returnTo"));
  if (!(await coreAnswers())) return NextResponse.redirect(new URL(signInPage(returnTo, "unavailable"), cfg.publicUrl));
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = base64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
  const state = base64url(crypto.getRandomValues(new Uint8Array(16)));
  const nonce = base64url(crypto.getRandomValues(new Uint8Array(16)));
  const url = new URL(`${cfg.issuer}/oauth/authorize`);
  url.search = new URLSearchParams({
    response_type: "code",
    client_id: cfg.clientId,
    redirect_uri: `${cfg.publicUrl}/api/auth/callback`,
    scope: KADR_SCOPES,
    ui_locales: signInLocale(returnTo),
    state,
    nonce,
    code_challenge: challenge,
    code_challenge_method: "S256",
    ...(request.nextUrl.searchParams.get("login_hint") ? { login_hint: request.nextUrl.searchParams.get("login_hint") as string } : {}),
  }).toString();
  const response = NextResponse.redirect(url);
  response.headers.set("Referrer-Policy", "no-referrer");
  response.cookies.set(
    OIDC_COOKIE,
    JSON.stringify({ state, verifier, nonce, returnTo }),
    { httpOnly: true, secure: cfg.secure, sameSite: "lax", path: "/api/auth", maxAge: 600 },
  );
  return response;
}
