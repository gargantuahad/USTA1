import { describe, expect, it } from "vitest";

import { parseFilters } from "./filters";

describe("parseFilters", () => {
  it("turns tenge into tiyn and keeps valid values", () => {
    expect(parseFilters({ query: " лого ", min_price: "5000", max_price: "20 000", category_id: "3", sort_by: "price_asc", page: "2" })).toEqual({
      query: "лого",
      category_id: 3,
      min_price: 500_000,
      max_price: 2_000_000,
      delivery_days: undefined,
      min_rating: undefined,
      sort_by: "price_asc",
      page: 2,
    });
  });
  it("drops junk instead of sending it to the API", () => {
    const filters = parseFilters({ category_id: "abc", min_price: "-1", min_rating: "9", sort_by: "drop table", page: "0" });
    expect(filters).toMatchObject({ category_id: undefined, min_price: undefined, min_rating: undefined, sort_by: "relevance", page: 1 });
  });
});
