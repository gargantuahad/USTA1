import createClient from "openapi-fetch";

import type { paths } from "./schema";

/** How the browser client gets an access token. The session entity plugs itself in here, so the
 * shared layer never imports from the layers above it. */
export interface TokenSource {
  getToken(): string | null;
  /** Get a new access token from the refresh cookie, or null if the session is over. */
  refresh(): Promise<string | null>;
}

let tokens: TokenSource = { getToken: () => null, refresh: async () => null };

export function configureAuth(source: TokenSource): void {
  tokens = source;
}

const NO_RETRY = ["/auth/login", "/auth/refresh", "/auth/logout"];

/** Read and drop a response we don't need. Chromium keeps a request open until its body is
 * read, so an unread 401 would hold a connection and keep the page from ever going idle. */
export async function discardBody(response: Response): Promise<void> {
  await response.text().catch(() => undefined);
}

/** Adds the access token. On a 401 it refreshes the token once and repeats the request. */
async function authFetch(request: Request): Promise<Response> {
  const retry = request.clone();
  const token = tokens.getToken();
  if (token) request.headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(request);
  if (response.status !== 401 || NO_RETRY.some((path) => request.url.includes(path))) return response;
  const fresh = await tokens.refresh();
  if (!fresh) return response;
  await discardBody(response);
  retry.headers.set("Authorization", `Bearer ${fresh}`);
  return fetch(retry);
}

/** The API client for client components. Same-origin, through the /api/v1 proxy (src/proxy.ts). */
export const api = createClient<paths>({ baseUrl: "", fetch: authFetch, credentials: "same-origin" });
