/** The site's Content-Security-Policy, sent with every page by src/proxy.ts.
 *
 * Scripts and styles run only from this origin or with the request's nonce: Next.js finds the
 * nonce in the policy and adds it to its own inline scripts, and 'strict-dynamic' lets those
 * load the page's chunks. Nothing else (an injected <script>, an inline handler) runs. */
export function contentSecurityPolicy(nonce: string, { dev = false, https = false } = {}): string {
  return [
    "default-src 'self'",
    // React's development build needs eval for its debugging aids; production never does.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    // The dev server injects styles without a nonce.
    `style-src 'self' ${dev ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    // Gig images and avatars are https links; the API's MEDIA_ALLOWED_HOSTS narrows them.
    "img-src 'self' data: blob: https:",
    "font-src 'self'",
    // The API is same-origin (the /api/v1 proxy). ws: is the dev server's hot reload.
    `connect-src 'self'${dev ? " ws:" : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    // What the policy blocks shows up under Admin > Errors. (report-to, its successor, needs an
    // absolute URL and is not in every browser yet.)
    "report-uri /api/v1/csp-reports",
    ...(https ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
}

/** A fresh, unguessable nonce for one response. */
export function createNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes));
}
