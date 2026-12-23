import type { Locale } from "../config";
import en from "./en";
import ky from "./ky";
import ru, { type Dictionary } from "./ru";

const DICTIONARIES: Record<Locale, Dictionary> = { ru, ky, en };

export function getDictionary(lang: Locale): Dictionary {
  return DICTIONARIES[lang];
}

export type { Dictionary };
