import type { Category } from "@/shared/api";
import type { Locale } from "@/shared/i18n";

/** The category's name in the visitor's language. `name` is the Russian one, and the fallback. */
export function categoryName(category: Pick<Category, "name" | "translations">, lang: Locale): string {
  return (lang === "ru" ? null : category.translations?.[lang]) || category.name;
}
