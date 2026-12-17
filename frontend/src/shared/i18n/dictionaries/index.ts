import type { Locale } from "../config";
import en from "./en";
import kk from "./kk";
import ru, { type Dictionary } from "./ru";

const DICTIONARIES: Record<Locale, Dictionary> = { ru, kk, en };

export function getDictionary(lang: Locale): Dictionary {
  return DICTIONARIES[lang];
}

export type { Dictionary };
