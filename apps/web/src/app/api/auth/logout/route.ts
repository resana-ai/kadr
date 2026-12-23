import { type NextRequest, NextResponse } from "next/server";
import { clearSession, ORG_COOKIE, oidcConfig, REFRESH_COOKIE, revoke } from "@/lib/session-edge";

export async function POST(request: NextRequest) {
  const cfg = oidcConfig();
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (refresh) await revoke(refresh);
  const target = new URL(`${cfg.issuer}/oauth/logout`);
  target.searchParams.set("client_id", cfg.clientId);
  target.searchParams.set("post_logout_redirect_uri", `${cfg.publicUrl}/signin`);
  const response = NextResponse.redirect(target, 303);
  clearSession(response);
  response.cookies.delete(ORG_COOKIE);
  return response;
}
