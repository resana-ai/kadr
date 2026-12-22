import { validPagePath } from "./lib/route-segments";
import createMiddleware from "next-intl/middleware";
import { type NextRequest, NextResponse } from "next/server";
import { routing } from "./i18n/routing";
import { signInPage } from "./lib/return-to";
import { refreshIfNeeded } from "./lib/session-edge";

const intl = createMiddleware(routing);

function isPublic(pathname: string): boolean {
  return /^\/(?:(?:fa|en)\/)?(?:signin|docs)\/?$/.test(pathname);
}

export default async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (!validPagePath(pathname)) return new NextResponse(null, { status: 404 });
  const session = await refreshIfNeeded(request);
  if (session.changed) {
    const again = NextResponse.redirect(request.nextUrl);
    session.apply(again);
    return again;
  }
  if (!session.token && !isPublic(pathname)) {
    const params = new URLSearchParams(search);
    let next = pathname + search;
    if (params.has("_rsc")) {
      params.delete("_rsc");
      next = pathname + (params.size ? "?" + params.toString() : "");
    }
    const url = new URL(signInPage(next, session.unavailable ? "unavailable" : undefined), request.url);
    const redirect = NextResponse.redirect(url);
    session.apply(redirect);
    return redirect;
  }
  return intl(request);
}

export const config = {
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
