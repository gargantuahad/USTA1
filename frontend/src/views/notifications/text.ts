import type { Notification } from "@/shared/api";
import { fmt, type Dictionary, type Locale } from "@/shared/i18n";
import { formatMoney } from "@/shared/lib/money";

/** A notification in the visitor's language. The API sends the kind and its data; the English
 * text it also sends is for kinds this site does not know, and for old notifications. */
export function notificationText(
  item: Pick<Notification, "type" | "title" | "message" | "params">,
  t: Dictionary,
  lang: Locale,
): { title: string; text: string } {
  const template = (t.notifications.types as Record<string, { title: string; text: string } | undefined>)[item.type];
  if (!template) return { title: item.title, text: item.message };

  const values: Record<string, string | number> = {};
  for (const [key, value] of Object.entries(item.params ?? {})) {
    if (typeof value === "string" || typeof value === "number") values[key] = value;
  }
  if (typeof values.amount === "number") values.amount = formatMoney(values.amount, String(values.currency), lang);
  const words: Record<string, string> = item.type === "report_to_review" ? { reason: t.report.reasons[values.reason as keyof typeof t.report.reasons] } : {};
  if (values.outcome) words.outcome = t.notifications.outcomes[values.outcome as keyof typeof t.notifications.outcomes];
  const text = fmt(template.text, { ...values, ...words });
  return { title: template.title, text: /\{\w+\}/.test(template.text) && !Object.keys(values).length ? item.message : text };
}
