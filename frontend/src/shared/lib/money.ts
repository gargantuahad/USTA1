import { CURRENCY } from "../config/market";
import { LOCALE_TAGS, type Locale } from "../i18n/config";

/** Amounts travel as integers in the smallest unit (tyiyn: 100 tyiyn = 1 som). */
const MINOR_UNITS = 100;

// Currencies whose narrow symbol most fonts cannot draw yet, so they get the word instead: the
// som sign (⃀) only entered Unicode in 2021.
const WORD_SYMBOL = new Set(["KGS"]);

function currencyFormat(lang: Locale, currency: string, digits: number): Intl.NumberFormat {
  return new Intl.NumberFormat(LOCALE_TAGS[lang], {
    style: "currency",
    currency,
    currencyDisplay: WORD_SYMBOL.has(currency) ? "symbol" : "narrowSymbol",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** 300000 tyiyn in Russian is "3 000 сом". Fractions are shown only when there are some. */
export function formatMoney(minor: number, currency = CURRENCY, lang: Locale = "ru"): string {
  return currencyFormat(lang, currency, minor % MINOR_UNITS === 0 ? 0 : 2).format(minor / MINOR_UNITS);
}

/** The currency as it appears next to prices: "сом" in Russian and Kyrgyz, "KGS" in English. */
export function currencyUnit(lang: Locale, currency = CURRENCY): string {
  return currencyFormat(lang, currency, 0).formatToParts(0).find((part) => part.type === "currency")?.value ?? currency;
}

/** "3 000,50" or "3000.5" typed into a form, as tyiyn. null when it is not a valid amount. */
export function parseMoney(input: string): number | null {
  const cleaned = input
    .replace(/[\s\u00a0\u202f]/g, "")
    .replace(/(₸|⃀|сом|som|kgs|kzt)$/iu, "")
    .replace(",", ".");
  if (!/^\d+(\.\d{0,2})?$/.test(cleaned)) return null;
  return Math.round(Number(cleaned) * MINOR_UNITS);
}

/** Tyiyn as a plain number for an input field: 300050 is "3000.5". */
export function toMajor(minor: number): string {
  return String(minor / MINOR_UNITS);
}
