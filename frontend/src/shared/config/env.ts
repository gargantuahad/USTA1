/** Path prefix of the API. The browser calls it on the site's own origin and proxy.ts
 * forwards it to the API server, so the refresh cookie stays first-party. */
export const API_PREFIX = "/api/v1";

/** Where the Next.js server reaches the API (server rendering and the /api/v1 proxy). Read
 * when the server starts, so one build serves every environment. */
export function serverApiUrl(): string {
  return process.env.API_URL ?? "http://localhost:8000";
}

/** How people reach support: an email address, a link (Telegram, WhatsApp) or a phone number.
 * Shown on the help page. Server-only and read at start-up. */
export const SUPPORT_CONTACT = process.env.SUPPORT_CONTACT ?? "";

/** Public URL of this site, for canonical links, the sitemap and Open Graph tags. Server-only
 * and read at start-up, like API_URL. */
export const SITE_URL = process.env.SITE_URL ?? "http://localhost:3000";
