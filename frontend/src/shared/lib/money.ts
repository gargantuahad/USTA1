import { LOCALE_TAGS, type Locale } from "../i18n/config";

/** Amounts travel as integers in the smallest unit (tiyn: 100 tiyn = 1 tenge). */
const MINOR_UNITS = 100;

/** 1500000 tiyn in Russian is "15 000 ₸". Kopecks are shown only when there are some. */
export function formatMoney(minor: number, currency = "KZT", lang: Locale = "ru"): string {
  const whole = minor % MINOR_UNITS === 0;
  return new Intl.NumberFormat(LOCALE_TAGS[lang], {
    style: "currency",
    currency,
    currencyDisplay: "narrowSymbol",
    minimumFractionDigits: whole ? 0 : 2,
    maximumFractionDigits: whole ? 0 : 2,
  }).format(minor / MINOR_UNITS);
}

/** "15 000,50" or "15000.5" typed into a form, as tiyn. null when it is not a valid amount. */
export function parseMoney(input: string): number | null {
  const cleaned = input.replace(/[\s ₸]/g, "").replace(",", ".");
  if (!/^\d+(\.\d{0,2})?$/.test(cleaned)) return null;
  return Math.round(Number(cleaned) * MINOR_UNITS);
}

/** Tiyn as a plain number for an input field: 1500050 is "15000.5". */
export function toMajor(minor: number): string {
  return String(minor / MINOR_UNITS);
}
