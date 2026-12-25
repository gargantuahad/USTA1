import { SearchIcon } from "lucide-react";
import Link from "next/link";

import { categoryName } from "@/entities/category";
import { GigGrid } from "@/entities/gig";
import { serverApi } from "@/shared/api/server";
import { getDictionary, localePath, type Locale } from "@/shared/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

export async function HomePage({ lang }: { lang: Locale }) {
  const t = getDictionary(lang);
  const [categories, latest] = await Promise.all([
    serverApi.GET("/api/v1/categories"),
    serverApi.GET("/api/v1/gigs", { params: { query: { sort_by: "newest", limit: 8 } } }),
  ]);
  const gigs = latest.data?.items ?? [];
  const steps = [
    [t.home.how1Title, t.home.how1Text],
    [t.home.how2Title, t.home.how2Text],
    [t.home.how3Title, t.home.how3Text],
  ] as const;

  return (
    <div className="space-y-12">
      <section className="bg-muted/50 rounded-2xl px-6 py-12 text-center sm:py-16">
        <h1 className="mx-auto max-w-2xl text-3xl font-bold tracking-tight sm:text-4xl">{t.home.heroTitle}</h1>
        <p className="text-muted-foreground mx-auto mt-3 max-w-xl">{t.home.heroSubtitle}</p>
        <form action={localePath(lang, "/search")} role="search" className="mx-auto mt-6 flex max-w-lg gap-2">
          <label htmlFor="hero-query" className="sr-only">{t.search.query}</label>
          <Input id="hero-query" name="query" placeholder={t.home.searchPlaceholder} className="h-10 bg-background" maxLength={100} />
          <button type="submit" className={buttonVariants({ size: "lg", className: "h-10" })}>
            <SearchIcon aria-hidden />
            {t.home.searchButton}
          </button>
        </form>
      </section>

      {categories.data?.length ? (
        <section aria-labelledby="categories-title">
          <h2 id="categories-title" className="mb-3 text-xl font-semibold">{t.home.categories}</h2>
          <ul className="flex flex-wrap gap-2">
            {categories.data.map((category) => (
              <li key={category.id}>
                {/* prefetch off, here, on the cards and in the footer: every link in view would cost the
                    visitor's mobile data and a page render on the server. */}
                <Link href={`${localePath(lang, "/search")}?category_id=${category.id}`} prefetch={false} className={buttonVariants({ variant: "outline", size: "sm" })}>
                  {categoryName(category, lang)}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-labelledby="latest-title">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 id="latest-title" className="text-xl font-semibold">{t.home.latest}</h2>
          <Link href={localePath(lang, "/search")} className="text-primary text-sm hover:underline">{t.home.seeAll}</Link>
        </div>
        {gigs.length ? <GigGrid gigs={gigs} lang={lang} t={t} /> : <p className="text-muted-foreground">{t.common.empty}</p>}
      </section>

      <section aria-labelledby="how-title">
        <h2 id="how-title" className="mb-4 text-xl font-semibold">{t.home.howTitle}</h2>
        <ol className="grid gap-4 sm:grid-cols-3">
          {steps.map(([title, text], index) => (
            <li key={title} className="rounded-xl border p-4">
              <span className="text-primary text-sm font-semibold">{index + 1}</span>
              <h3 className="mt-1 font-medium">{title}</h3>
              <p className="text-muted-foreground mt-1 text-sm">{text}</p>
            </li>
          ))}
        </ol>
        <Link href={`${localePath(lang, "/register")}?role=seller`} className={buttonVariants({ variant: "outline", className: "mt-4" })}>
          {t.home.becomeSeller}
        </Link>
      </section>
    </div>
  );
}
