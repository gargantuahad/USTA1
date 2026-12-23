import { NextResponse, type NextRequest } from "next/server";

import { isLocale, LOCALE_COOKIE, matchLocale } from "@/shared/i18n/config";

const ONE_YEAR = 60 * 60 * 24 * 365;

/** Every page lives under a language prefix (/ru, /ky, /en). A path without one, such as the
 * links in our emails or the payment return URL, is redirected to the visitor's language: the
 * one they last browsed in (cookie), else their browser's. */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const first = pathname.split("/")[1];
  if (isLocale(first)) {
    if (request.cookies.get(LOCALE_COOKIE)?.value === first) return;
    const response = NextResponse.next();
    response.cookies.set(LOCALE_COOKIE, first, { path: "/", maxAge: ONE_YEAR, sameSite: "lax" });
    return response;
  }

  const saved = request.cookies.get(LOCALE_COOKIE)?.value;
  const lang = isLocale(saved) ? saved : matchLocale(request.headers.get("accept-language"));
  const url = request.nextUrl.clone();
  url.pathname = `/${lang}${pathname === "/" ? "" : pathname}`;
  return NextResponse.redirect(url);
}

export const config = {
  // Not the API rewrite, Next's own files, or anything with a file extension (robots.txt, icons).
  matcher: ["/((?!api|_next|.*\\..*).*)"],
};
