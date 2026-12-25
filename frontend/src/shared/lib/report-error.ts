import { API_PREFIX } from "../config/env";

const MAX_PER_PAGE = 5;
const sent = new Set<string>();

/** Tell the API about an error in this browser, for Admin > Errors. No personal data: the
 * message, and the page's path without its query (links in emails carry tokens there). */
export function reportError(error: unknown): void {
  // Failed requests are not bugs of the page, and the API records its own errors.
  if (error instanceof TypeError && /fetch|load failed|network/i.test(error.message)) return;
  if (error instanceof Error && (error.name === "ApiError" || error.name === "AbortError")) return;
  const message = (error instanceof Error ? `${error.name}: ${error.message}` : String(error)).slice(0, 1000);
  if (!message || sent.has(message) || sent.size >= MAX_PER_PAGE) return;
  sent.add(message);
  void fetch(`${API_PREFIX}/client-errors`, {
    method: "POST",
    keepalive: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, path: window.location.pathname.slice(0, 500) }),
  }).catch(() => undefined);
}

/** Report errors nothing else caught. Returns the function that stops it. */
export function watchErrors(): () => void {
  // Without a file name it is a script of another origin or of a browser extension.
  const onError = (event: ErrorEvent) => {
    if (event.filename.startsWith(window.location.origin)) reportError(event.error ?? event.message);
  };
  const onRejection = (event: PromiseRejectionEvent) => reportError(event.reason);
  window.addEventListener("error", onError);
  window.addEventListener("unhandledrejection", onRejection);
  return () => {
    window.removeEventListener("error", onError);
    window.removeEventListener("unhandledrejection", onRejection);
  };
}
