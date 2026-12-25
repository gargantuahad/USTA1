import { StarIcon } from "lucide-react";

import { categoryName } from "@/entities/category";
import { GigImage } from "@/entities/gig";
import { FavoriteButton } from "@/features/favorite-toggle";
import { OrderPanel } from "@/features/order-gig";
import { ReportButton } from "@/features/report";
import { TakeDownGig } from "@/features/take-down-gig";
import type { Gig, Review } from "@/shared/api";
import { fmt, type Dictionary, type Locale } from "@/shared/i18n";
import { formatDate } from "@/shared/lib/dates";
import { Avatar, AvatarFallback, AvatarImage } from "@/shared/ui/avatar";
import { Badge } from "@/shared/ui/badge";
import { FormMessage } from "@/shared/ui/field";

function initials(name: string) {
  return name.split(/\s+/).map((part) => part[0] ?? "").join("").slice(0, 2).toUpperCase();
}

/** The whole gig page body. No hooks, so the server page and the client preview both use it. */
export function GigDetails({ gig, reviews, lang, t }: { gig: Gig; reviews: Review[]; lang: Locale; t: Dictionary }) {
  const images = [...gig.images].sort((a, b) => a.sort_order - b.sort_order);
  const [cover, ...more] = images;

  return (
    <article className="grid gap-8 lg:grid-cols-[1fr_22rem]">
      <div className="min-w-0 space-y-6">
        {gig.status !== "active" ? <FormMessage tone="info">{t.gig.preview}</FormMessage> : null}
        <header className="space-y-3">
          <p className="text-muted-foreground text-sm">{categoryName(gig.category, lang)}</p>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{gig.title}</h1>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className="flex items-center gap-2">
              <Avatar className="size-7">
                {gig.seller.avatar_url ? <AvatarImage src={gig.seller.avatar_url} alt="" /> : null}
                <AvatarFallback>{initials(gig.seller.full_name)}</AvatarFallback>
              </Avatar>
              <span className="font-medium">{gig.seller.full_name}</span>
            </span>
            {gig.seller.seller_level ? <Badge variant="secondary">{fmt(t.gig.level, { level: gig.seller.seller_level })}</Badge> : null}
            <span className="flex items-center gap-1">
              <StarIcon className="size-4 fill-amber-400 text-amber-400" aria-hidden />
              {gig.review_count ? fmt(t.gig.reviewsCount, { rating: gig.rating.toFixed(1), count: gig.review_count }) : "—"}
            </span>
            <span className="text-muted-foreground">{fmt(t.gig.ordersCount, { count: gig.orders_count })}</span>
            <FavoriteButton gigId={gig.id} />
          </div>
        </header>

        <GigImage src={cover?.url} alt={gig.title} className="aspect-video w-full rounded-xl" />
        {more.length ? (
          <ul className="grid grid-cols-4 gap-2">
            {more.map((image) => (
              <li key={image.id}>
                <GigImage src={image.url} alt="" className="aspect-[4/3] w-full rounded-lg" />
              </li>
            ))}
          </ul>
        ) : null}

        <section aria-labelledby="about-title">
          <h2 id="about-title" className="mb-2 text-lg font-semibold">{t.gig.description}</h2>
          <p className="leading-relaxed whitespace-pre-line">{gig.description}</p>
          {gig.tags.length ? (
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {gig.tags.map((tag) => (
                <li key={tag}><Badge variant="outline">{tag}</Badge></li>
              ))}
            </ul>
          ) : null}
        </section>

        {gig.faq.length ? (
          <section aria-labelledby="faq-title">
            <h2 id="faq-title" className="mb-2 text-lg font-semibold">{t.gig.faq}</h2>
            <div className="divide-y rounded-xl border">
              {gig.faq.map((item) => (
                <details key={item.question} className="group p-3">
                  <summary className="cursor-pointer font-medium">{item.question}</summary>
                  <p className="text-muted-foreground mt-2 text-sm whitespace-pre-line">{item.answer}</p>
                </details>
              ))}
            </div>
          </section>
        ) : null}

        <section aria-labelledby="reviews-title">
          <h2 id="reviews-title" className="mb-2 text-lg font-semibold">{t.gig.reviews}</h2>
          {reviews.length ? (
            <ul className="space-y-4">
              {reviews.map((review) => (
                <li key={review.id} className="rounded-xl border p-4">
                  <div className="flex items-center justify-between gap-2 text-sm">
                    <span className="font-medium">{review.reviewer_name}</span>
                    <span className="text-muted-foreground">{formatDate(review.created_at, lang)}</span>
                  </div>
                  <p className="mt-1 text-amber-500">
                    <span aria-hidden>
                      {"★".repeat(review.rating)}
                      <span className="text-muted-foreground/40">{"★".repeat(5 - review.rating)}</span>
                    </span>
                    <span className="sr-only">{fmt(t.gig.reviewRating, { rating: review.rating })}</span>
                  </p>
                  {review.comment ? <p className="mt-2 text-sm whitespace-pre-line">{review.comment}</p> : null}
                  {review.seller_response ? (
                    <div className="bg-muted mt-3 rounded-lg p-3 text-sm">
                      <p className="font-medium">{t.gig.sellerResponse}</p>
                      <p className="mt-1 whitespace-pre-line">{review.seller_response}</p>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground text-sm">{t.gig.noReviews}</p>
          )}
        </section>
        <div className="flex flex-wrap items-start gap-2">
          <ReportButton type="gig" id={gig.id} ownerId={gig.seller_id} />
          <ReportButton type="user" id={gig.seller_id} ownerId={gig.seller_id} label={t.report.seller} />
          <TakeDownGig gig={gig} />
        </div>
      </div>

      <aside className="lg:sticky lg:top-20 lg:self-start">
        <OrderPanel gig={gig} />
      </aside>
    </article>
  );
}
