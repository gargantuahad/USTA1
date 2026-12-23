"use client";

import { useSyncExternalStore } from "react";

import { api, configureAuth, discardBody, errorMessage, type Token, type User } from "@/shared/api";
import { API_PREFIX } from "@/shared/config/env";

export type Session =
  | { status: "loading"; user?: undefined }
  | { status: "anonymous"; user?: undefined }
  | { status: "authenticated"; user: User };

const LOADING: Session = { status: "loading" };
const ANONYMOUS: Session = { status: "anonymous" };

// The access token lives only in memory. The refresh token is an HttpOnly cookie the
// browser sends to /api/v1/auth/* and that scripts cannot read.
let accessToken: string | null = null;
let session: Session = LOADING;
const listeners = new Set<() => void>();

function setSession(next: Session): void {
  session = next;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useSession(): Session {
  return useSyncExternalStore(subscribe, () => session, () => LOADING);
}

export function getSession(): Session {
  return session;
}

/** Refresh tokens rotate on every use, and reusing an old one signs the user out everywhere.
 * So only one refresh runs at a time: per tab via the shared promise, and across tabs via a
 * Web Lock (the cookie jar is shared, so the next tab sends the already-rotated cookie). */
let refreshing: Promise<string | null> | null = null;

// The refresh cookie is HttpOnly, so scripts cannot tell whether one exists. This flag (not a
// secret: "1" or absent) remembers that this browser signed in, so visitors who never did don't
// call /auth/refresh on every page load. It is cleared when a refresh fails or on sign-out.
const SIGNED_IN_HINT = "usta.signed-in";

function hint(on: boolean): void {
  try {
    if (on) localStorage.setItem(SIGNED_IN_HINT, "1");
    else localStorage.removeItem(SIGNED_IN_HINT);
  } catch {
    // Storage can be unavailable (private mode, blocked); then we just always try to refresh.
  }
}

function mightBeSignedIn(): boolean {
  try {
    return localStorage.getItem(SIGNED_IN_HINT) === "1";
  } catch {
    return true;
  }
}

async function requestNewToken(): Promise<string | null> {
  const response = await fetch(`${API_PREFIX}/auth/refresh`, { method: "POST", credentials: "same-origin" });
  if (!response.ok) {
    await discardBody(response);
    // 401: the session is over. Keep the hint on anything else (rate limit, outage).
    if (response.status === 401) hint(false);
    return null;
  }
  const body = (await response.json()) as Token;
  hint(true);
  return body.access_token;
}

export function refreshAccessToken(): Promise<string | null> {
  refreshing ??= (async () => {
    try {
      const locks = typeof navigator !== "undefined" ? navigator.locks : undefined;
      accessToken = locks ? await locks.request("usta-auth-refresh", requestNewToken) : await requestNewToken();
    } catch {
      accessToken = null;
    }
    return accessToken;
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

configureAuth({
  getToken: () => accessToken,
  refresh: async () => {
    const token = await refreshAccessToken();
    if (!token) setSession(ANONYMOUS);
    return token;
  },
});

async function loadUser(): Promise<User | null> {
  const { data } = await api.GET("/api/v1/auth/me");
  setSession(data ? { status: "authenticated", user: data } : ANONYMOUS);
  return data ?? null;
}

let started = false;

/** Restore the session from the refresh cookie, once per page load. */
export async function bootstrapSession(): Promise<void> {
  if (started) return;
  started = true;
  if (!mightBeSignedIn()) {
    setSession(ANONYMOUS);
    return;
  }
  const token = await refreshAccessToken();
  if (!token) {
    setSession(ANONYMOUS);
    return;
  }
  await loadUser();
}

export class LoginError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function login(email: string, password: string): Promise<User> {
  const body = new URLSearchParams({ username: email, password });
  const response = await fetch(`${API_PREFIX}/auth/login`, {
    method: "POST",
    body,
    credentials: "same-origin",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new LoginError(errorMessage(payload, "Login failed"), response.status);
  accessToken = (payload as Token).access_token;
  hint(true);
  const user = await loadUser();
  if (!user) throw new LoginError("Login failed", 500);
  return user;
}

/** Use a token the API just issued (password change revokes the old sessions). */
export async function adoptToken(token: Token): Promise<void> {
  accessToken = token.access_token;
  hint(true);
  await loadUser();
}

export async function reloadUser(): Promise<void> {
  await loadUser();
}

export async function logout(): Promise<void> {
  await fetch(`${API_PREFIX}/auth/logout`, { method: "POST", credentials: "same-origin" })
    .then(discardBody)
    .catch(() => undefined);
  accessToken = null;
  hint(false);
  setSession(ANONYMOUS);
}
