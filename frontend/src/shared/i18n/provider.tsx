"use client";

import { createContext, useContext, useMemo, type ReactNode } from "react";

import { fmt, localePath, type Locale } from "./config";
import type { Dictionary } from "./dictionaries";

type I18n = {
  lang: Locale;
  t: Dictionary;
  /** A path in the current language: href("/orders") is "/ru/orders". */
  href: (path: string) => string;
  fmt: typeof fmt;
};

const I18nContext = createContext<I18n | null>(null);

export function I18nProvider({ lang, dictionary, children }: { lang: Locale; dictionary: Dictionary; children: ReactNode }) {
  const value = useMemo<I18n>(
    () => ({ lang, t: dictionary, href: (path) => localePath(lang, path), fmt }),
    [lang, dictionary],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18n {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n must be used inside <I18nProvider>");
  return value;
}
