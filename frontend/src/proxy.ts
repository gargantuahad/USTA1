import { NextResponse, type NextRequest } from "next/server";

import { API_PREFIX, serverApiUrl, SITE_URL } from "@/shared/config/env";
import { isLocale, LOCALE_COOKIE, matchLocale } from "@/shared/i18n/config";
import { contentSecurityPolicy, createNonce } from "@/shared/lib/csp";

const ONE_YEAR = 60 * 60 * 24 * 365;
const DEV = process.env.NODE_ENV === "development";

/** Every page lives under a language prefix (/ru, /ky, /en). A path without one, such as the
 * links in our emails or the payment return URL, is redirected to the visitor's language: the
 * one they last browsed in (cookie), else their browser's.
 *
 * /api/v1/* is forwarded to the API, so the browser talks to one origin and the HttpOnly refresh
 * cookie is first-party (no CORS). This is done here rather than as a rewrite in next.config.ts,
 * which would freeze API_URL at build time. Next sets X-Forwarded-For to the visitor's address
 * when the request has none, and passes a load balancer's on unchanged. */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (pathname === API_PREFIX || pathname.startsWith(`${API_PREFIX}/`)) {
    return NextResponse.rewrite(new URL(`${pathname}${search}`, serverApiUrl()));
  }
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
  // The API, and every page; not Next's own files or anything with a file extension (robots.txt,
  // icons). Uploaded images under /api/v1/media have extensions, so the API path comes first.
  matcher: ["/api/v1/:path*", "/((?!api|_next|.*\\..*).*)"],
};
