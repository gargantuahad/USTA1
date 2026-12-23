import { NextResponse, type NextRequest } from "next/server";

import { SITE_URL } from "@/shared/config/env";
import { isLocale, LOCALE_COOKIE, matchLocale } from "@/shared/i18n/config";
import { contentSecurityPolicy, createNonce } from "@/shared/lib/csp";

const ONE_YEAR = 60 * 60 * 24 * 365;
const DEV = process.env.NODE_ENV === "development";

/** Every page lives under a language prefix (/ru, /ky, /en). A path without one, such as the
 * links in our emails or the payment return URL, is redirected to the visitor's language: the
 * one they last browsed in (cookie), else their browser's. */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const first = pathname.split("/")[1];
  if (isLocale(first)) {
    // A new nonce per page. Next reads it from the request's policy and adds it to its scripts.
    const nonce = createNonce();
    const policy = contentSecurityPolicy(nonce, { dev: DEV, https: SITE_URL.startsWith("https://") });
    const headers = new Headers(request.headers);
    headers.set("content-security-policy", policy);
    const response = NextResponse.next({ request: { headers } });
    response.headers.set("Content-Security-Policy", policy);
    if (request.cookies.get(LOCALE_COOKIE)?.value !== first) {
      response.cookies.set(LOCALE_COOKIE, first, { path: "/", maxAge: ONE_YEAR, sameSite: "lax" });
    }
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
