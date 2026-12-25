// A plain module (no "use client"): the server route needs the real array, and values imported
// from a client module arrive in server components as client references, not data.
export const ADMIN_SECTIONS = [
  "overview",
  "moderation",
  "reports",
  "disputes",
  "users",
  "finance",
  "categories",
  "audit",
  "errors",
] as const;
export type AdminSection = (typeof ADMIN_SECTIONS)[number];

export function isAdminSection(value: string): value is AdminSection {
  return (ADMIN_SECTIONS as readonly string[]).includes(value);
}
