import { parseMoney } from "@/shared/lib/money";

export type Raw = Record<string, string | string[] | undefined>;
export const SORTS = ["relevance", "newest", "price_asc", "price_desc", "rating", "delivery_time"] as const;
export type Sort = (typeof SORTS)[number];

function one(raw: Raw, key: string): string {
  const value = raw[key];
  return (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
}

function positiveInt(value: string): number | undefined {
  const number = Number(value);
  return Number.isInteger(number) && number > 0 ? number : undefined;
}

/** Search filters arrive as URL parameters (shareable, crawlable); prices in tenge. */
export function parseFilters(raw: Raw) {
  const sort = one(raw, "sort_by");
  const rating = Number(one(raw, "min_rating"));
  const money = (key: string) => {
    const value = one(raw, key);
    return value ? (parseMoney(value) ?? undefined) : undefined;
  };
  return {
    query: one(raw, "query").slice(0, 100) || undefined,
    category_id: positiveInt(one(raw, "category_id")),
    min_price: money("min_price"),
    max_price: money("max_price"),
    delivery_days: positiveInt(one(raw, "delivery_days")),
    min_rating: rating > 0 && rating <= 5 ? rating : undefined,
    sort_by: (SORTS as readonly string[]).includes(sort) ? (sort as Sort) : "relevance",
    page: positiveInt(one(raw, "page")) ?? 1,
  };
}
