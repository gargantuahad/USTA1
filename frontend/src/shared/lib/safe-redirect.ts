/** Only same-site paths: "/ru/orders" yes; "//evil.example", "https://evil.example" or
 * "/\\evil.example" no (open-redirect protection for ?next= and ?return=). */
export function safeRedirect(target: string | null | undefined, fallback: string): string {
  if (!target || !target.startsWith("/") || target.startsWith("//") || target.includes("\\")) return fallback;
  return target;
}
