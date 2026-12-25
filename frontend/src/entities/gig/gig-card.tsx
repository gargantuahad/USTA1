import { StarIcon } from "lucide-react";
import Link from "next/link";

import type { GigListItem } from "@/shared/api";
import { fmt, localePath, type Dictionary, type Locale } from "@/shared/i18n";
import { formatMoney } from "@/shared/lib/money";
import { Card } from "@/shared/ui/card";
import { CURRENCY } from "@/shared/config/market";

import { GigImage } from "./gig-image";

/** A gig in a grid. Works in server and client components (no hooks). */
export function GigCard({ gig, lang, t }: { gig: GigListItem; lang: Locale; t: Dictionary }) {
  return (
    <Card className="gap-0 overflow-hidden p-0 transition-shadow hover:shadow-md">
      <Link href={localePath(lang, `/gigs/${gig.id}`)} prefetch={false} className="flex h-full flex-col">
        <GigImage src={gig.main_image} alt="" className="aspect-[4/3] w-full" />
        <div className="flex flex-1 flex-col gap-2 p-3">
          <span className="text-muted-foreground text-xs">{gig.seller.full_name}</span>
          <h3 className="line-clamp-2 text-sm leading-snug font-medium">{gig.title}</h3>
          <div className="mt-auto flex items-center justify-between text-sm">
            <span className="flex items-center gap-1">
              <StarIcon className="size-3.5 fill-amber-400 text-amber-400" aria-hidden />
              <span aria-hidden>
                {gig.review_count ? fmt(t.gig.reviewsCount, { rating: gig.rating.toFixed(1), count: gig.review_count }) : "—"}
              </span>
              <span className="sr-only">
                {gig.review_count
                  ? fmt(t.gig.ratingLabel, { rating: gig.rating.toFixed(1), count: gig.review_count })
                  : t.gig.noReviews}
              </span>
            </span>
            {gig.min_price != null ? (
              <span className="font-semibold">
                {fmt(t.common.from, { price: formatMoney(gig.min_price, gig.currency ?? CURRENCY, lang) })}
              </span>
            ) : null}
          </div>
        </div>
      </Link>
    </Card>
  );
}

export function GigGrid({ gigs, lang, t }: { gigs: GigListItem[]; lang: Locale; t: Dictionary }) {
  return (
    <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {gigs.map((gig) => (
        <li key={gig.id}>
          <GigCard gig={gig} lang={lang} t={t} />
        </li>
      ))}
    </ul>
  );
}
