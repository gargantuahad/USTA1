// Kyrgyzstan pilot: Russian (default) and Kyrgyz, plus English. Kazakh (kk) returns, from git
// history, when the site launches in Kazakhstan.
export const LOCALES = ["ru", "ky", "en"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "ru";
export const LOCALE_COOKIE = "NEXT_LOCALE";

/** BCP 47 tags for Intl (numbers, money, dates). */
export const LOCALE_TAGS: Record<Locale, string> = { ru: "ru-KG", ky: "ky-KG", en: "en-US" };
export const LOCALE_NAMES: Record<Locale, string> = { ru: "Русский", ky: "Кыргызча", en: "English" };

export function isLocale(value: string | undefined | null): value is Locale {
  return !!value && (LOCALES as readonly string[]).includes(value);
}

/** "/gigs/5" in Kyrgyz is "/ky/gigs/5". */
export function localePath(lang: Locale, path: string): string {
  return `/${lang}${path === "/" ? "" : path}`;
}

/** Fill {placeholders} in a translated string. */
export function fmt(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => (key in values ? String(values[key]) : match));
}

/** Pick the best supported locale from an Accept-Language header. */
export function matchLocale(acceptLanguage: string | null | undefined): Locale {
  const wanted = (acceptLanguage ?? "")
    .split(",")
    .map((part) => {
      const [tag = "", q] = part.trim().split(";q=");
      return { lang: tag.toLowerCase().split("-")[0] ?? "", q: q ? Number(q) : 1 };
    })
    .filter((entry) => entry.lang && !Number.isNaN(entry.q))
    .sort((a, b) => b.q - a.q);
  return wanted.find((entry) => isLocale(entry.lang))?.lang as Locale | undefined ?? DEFAULT_LOCALE;
}
