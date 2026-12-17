"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { LOCALE_COOKIE, LOCALE_NAMES, LOCALES, useI18n, type Locale } from "@/shared/i18n";
import { cn } from "@/shared/lib/utils";

function remember(lang: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${lang}; path=/; max-age=31536000; samesite=lax`;
}

/** Links to the same page in the other languages. A full navigation, so the server renders the
 * page and its metadata in the new language. */
export function LocaleSwitcher({ className }: { className?: string }) {
  const { lang, t } = useI18n();
  const pathname = usePathname();
  const query = useSearchParams().toString();
  const rest = pathname.split("/").slice(2).join("/");

  return (
    <nav aria-label={t.nav.language} className={cn("flex items-center gap-1 text-xs", className)}>
      {LOCALES.map((code) => (
        <a
          key={code}
          href={`/${code}${rest ? `/${rest}` : ""}${query ? `?${query}` : ""}`}
          hrefLang={code}
          lang={code}
          title={LOCALE_NAMES[code]}
          aria-current={code === lang ? "true" : undefined}
          onClick={() => remember(code)}
          className={cn(
            "rounded px-1.5 py-0.5 uppercase",
            code === lang ? "bg-muted font-semibold" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {code}
        </a>
      ))}
    </nav>
  );
}
