import type { Dictionary } from "../i18n/dictionaries";

/** The text to show for a failed request: rate limits get a translated message, everything
 * else the API's own message. */
export function errorText(error: unknown, t: Dictionary): string | undefined {
  if (!error) return undefined;
  if (typeof error === "object" && "status" in error && error.status === 429) return t.common.tooManyRequests;
  return error instanceof Error ? error.message : t.common.error;
}
