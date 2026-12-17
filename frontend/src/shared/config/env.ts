/** Path prefix of the API. The browser calls it on the site's own origin; next.config.ts
 * rewrites it to the API server, so the refresh cookie stays first-party. */
export const API_PREFIX = "/api/v1";

/** Where the Next.js server reaches the API (server rendering and the rewrite). */
export function serverApiUrl(): string {
  return process.env.API_URL ?? "http://localhost:8000";
}

/** Public URL of this site, for canonical links, the sitemap and Open Graph tags. */
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
