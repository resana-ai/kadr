import { type NextRequest, NextResponse } from "next/server";
import { safeReturnTo } from "@/lib/return-to";
import { decodeClaims, ORG_COOKIE, oidcConfig, SESSION_COOKIE } from "@/lib/session-edge";

export async function POST(request: NextRequest) {
  const form = await request.formData();
  const org = String(form.get("org") ?? "");
  const claims = decodeClaims(request.cookies.get(SESSION_COOKIE)?.value);
  const orgs = Array.isArray(claims?.orgs) ? (claims.orgs as string[]) : [];
  const cfg = oidcConfig();
  const response = NextResponse.redirect(new URL(safeReturnTo(String(form.get("returnTo") ?? "/")), cfg.publicUrl), 303);
  if (orgs.includes(org)) {
    response.cookies.set(ORG_COOKIE, org, { httpOnly: true, secure: cfg.secure, sameSite: "lax", path: "/", maxAge: 31536000 });
  }
  return response;
}
