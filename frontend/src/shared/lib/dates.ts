import { LOCALE_TAGS, type Locale } from "../i18n/config";

export function formatDate(value: string | Date, lang: Locale, withTime = false): string {
  return new Intl.DateTimeFormat(LOCALE_TAGS[lang], {
    dateStyle: "medium",
    ...(withTime ? { timeStyle: "short" } : {}),
  }).format(typeof value === "string" ? new Date(value) : value);
}
