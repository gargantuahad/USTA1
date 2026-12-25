import type { Dictionary } from "../i18n/dictionaries";

/** An API message in the visitor's language. Keys with * match any words in that place. */
function translate(message: string, known: Record<string, string>): string | undefined {
  if (known[message]) return known[message];
  for (const [pattern, text] of Object.entries(known)) {
    if (!pattern.includes("*")) continue;
    const parts = pattern.split("*").map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    if (new RegExp(`^${parts.join(".+")}$`).test(message)) return text;
  }
  return undefined;
}

/** The text to show for a failed request, or undefined without an error. */
export function errorText(error: unknown, t: Dictionary): string | undefined {
  if (!error) return undefined;
  const status = typeof error === "object" && "status" in error ? error.status : undefined;
  if (status === 429) return t.common.tooManyRequests;
  // A TypeError is the browser's "Failed to fetch": no connection.
  if (!(error instanceof Error) || error instanceof TypeError) return t.common.error;
  const translated = translate(error.message, t.apiErrors);
  if (translated) return translated;
  // The API's validation errors read "title: String should have at least 5 characters".
  if (status === 422 && /^[\w.]+: /.test(error.message)) return t.common.checkFields;
  return error.message;
}
