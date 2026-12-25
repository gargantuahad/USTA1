import { categoryName } from "@/entities/category";
import { GigGrid } from "@/entities/gig";
import { serverApi } from "@/shared/api/server";
import { fmt, getDictionary, localePath, type Locale } from "@/shared/i18n";
import { currencyUnit, toMajor } from "@/shared/lib/money";
import { buttonVariants } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { NativeSelect } from "@/shared/ui/native-select";
import { Pagination } from "@/shared/ui/pagination";

import { parseFilters, SORTS, type Raw, type Sort } from "./filters";

const PAGE_SIZE = 20;

export async function SearchPage({ lang, searchParams }: { lang: Locale; searchParams: Raw }) {
  const t = getDictionary(lang);
  const filters = parseFilters(searchParams);
  const [results, categories] = await Promise.all([
    serverApi.GET("/api/v1/gigs", { params: { query: { ...filters, limit: PAGE_SIZE } } }),
    serverApi.GET("/api/v1/categories"),
  ]);
  const data = results.data;
  const base = localePath(lang, "/search");
  const sortLabels: Record<Sort, string> = {
    relevance: t.search.sortRelevance,
    newest: t.search.sortNewest,
    price_asc: t.search.sortPriceLow,
    price_desc: t.search.sortPriceHigh,
    rating: t.search.sortRating,
    delivery_time: t.search.sortDelivery,
  };

  function pageHref(page: number) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(searchParams)) {
      const first = Array.isArray(value) ? value[0] : value;
      if (first && key !== "page") params.set(key, first);
    }
    params.set("page", String(page));
    return `${base}?${params}`;
  }

  return (
    <div className="grid gap-6 md:grid-cols-[16rem_1fr]">
      <aside>
        <form action={base} className="grid gap-3 rounded-xl border p-4" aria-label={t.search.filters}>
          <h2 className="font-semibold">{t.search.filters}</h2>
          <div className="grid gap-1.5">
            <Label htmlFor="f-query">{t.search.query}</Label>
            <Input id="f-query" name="query" defaultValue={filters.query} maxLength={100} />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="f-category">{t.search.category}</Label>
            <NativeSelect id="f-category" name="category_id" defaultValue={filters.category_id ?? ""}>
              <option value="">{t.search.allCategories}</option>
              {categories.data?.map((category) => (
                <option key={category.id} value={category.id}>{categoryName(category, lang)}</option>
              ))}
            </NativeSelect>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="grid gap-1.5">
              <Label htmlFor="f-min">{fmt(t.search.minPrice, { currency: currencyUnit(lang) })}</Label>
              <Input id="f-min" name="min_price" inputMode="decimal" defaultValue={filters.min_price != null ? toMajor(filters.min_price) : ""} />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="f-max">{fmt(t.search.maxPrice, { currency: currencyUnit(lang) })}</Label>
              <Input id="f-max" name="max_price" inputMode="decimal" defaultValue={filters.max_price != null ? toMajor(filters.max_price) : ""} />
            </div>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="f-days">{t.search.deliveryDays}</Label>
            <Input id="f-days" name="delivery_days" type="number" min={1} defaultValue={filters.delivery_days ?? ""} />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="f-rating">{t.search.minRating}</Label>
            <NativeSelect id="f-rating" name="min_rating" defaultValue={filters.min_rating ?? ""}>
              <option value="">—</option>
              {[4.5, 4, 3].map((value) => (
                <option key={value} value={value}>{value}+</option>
              ))}
            </NativeSelect>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="f-sort">{t.search.sort}</Label>
            <NativeSelect id="f-sort" name="sort_by" defaultValue={filters.sort_by}>
              {SORTS.map((sort) => (
                <option key={sort} value={sort}>{sortLabels[sort]}</option>
              ))}
            </NativeSelect>
          </div>
          <div className="flex gap-2 pt-1">
            <button type="submit" className={buttonVariants({ className: "flex-1" })}>{t.search.apply}</button>
            <a href={base} className={buttonVariants({ variant: "outline" })}>{t.search.reset}</a>
          </div>
        </form>
      </aside>

      <section aria-labelledby="results-title" aria-live="polite">
        <div className="mb-4 flex items-baseline justify-between">
          <h1 id="results-title" className="text-2xl font-semibold">{t.search.title}</h1>
          {data ? <h2 className="text-muted-foreground text-sm font-normal">{fmt(t.search.results, { count: data.total })}</h2> : null}
        </div>
        {!data ? (
          <p role="alert" className="text-destructive">{t.common.error}</p>
        ) : data.items.length ? (
          <>
            <GigGrid gigs={data.items} lang={lang} t={t} />
            <Pagination
              page={data.page}
              totalPages={data.total_pages}
              hrefFor={pageHref}
              labels={{ prev: t.common.prev, next: t.common.next, page: fmt(t.common.page, { page: data.page, total: data.total_pages }) }}
            />
          </>
        ) : (
          <p className="text-muted-foreground py-12 text-center">{t.search.noResults}</p>
        )}
      </section>
    </div>
  );
}
