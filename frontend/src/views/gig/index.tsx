import type { Metadata } from "next";
import Link from "next/link";
import { cache } from "react";

import { serverApi } from "@/shared/api/server";
import { getDictionary, localePath, LOCALES, type Locale } from "@/shared/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { GigDetails } from "@/widgets/gig-details";

import { OwnerPreview } from "./owner-preview";

export function parseGigId(raw: string): number | null {
  const id = Number(raw);
  return Number.isInteger(id) && id > 0 ? id : null;
}

/** One request per render, shared by the page and its metadata. */
const loadGig = cache(async (id: number) => {
  const { data } = await serverApi.GET("/api/v1/gigs/{gig_id}", { params: { path: { gig_id: id } } });
  return data ?? null;
});

export async function gigMetadata(lang: Locale, rawId: string): Promise<Metadata> {
  const id = parseGigId(rawId);
  const gig = id ? await loadGig(id) : null;
  if (!gig) return { robots: { index: false } };
  const description = gig.short_description ?? gig.description.slice(0, 160);
  const image = [...gig.images].sort((a, b) => a.sort_order - b.sort_order)[0]?.url;
  return {
    title: gig.title,
    description,
    alternates: {
      canonical: localePath(lang, `/gigs/${gig.id}`),
      languages: Object.fromEntries(LOCALES.map((code) => [code, localePath(code, `/gigs/${gig.id}`)])),
    },
    openGraph: { title: gig.title, description, type: "website", images: image ? [{ url: image }] : undefined },
  };
}

export async function GigPage({ lang, rawId }: { lang: Locale; rawId: string }) {
  const t = getDictionary(lang);
  const id = parseGigId(rawId);
  const missing = (
    <div className="flex flex-col items-center gap-3 py-24 text-center">
      <h1 className="text-2xl font-semibold">{t.common.notFound}</h1>
      <p className="text-muted-foreground max-w-md">{t.common.notFoundHint}</p>
      <Link href={localePath(lang, "/search")} className={buttonVariants()}>{t.nav.search}</Link>
    </div>
  );
  if (!id) return missing;

  const gig = await loadGig(id);
  if (!gig) return <OwnerPreview gigId={id} notFound={missing} />;
  const reviews = await serverApi.GET("/api/v1/reviews/gig/{gig_id}", {
    params: { path: { gig_id: id }, query: { limit: 20 } },
  });
  return <GigDetails gig={gig} reviews={reviews.data?.items ?? []} lang={lang} t={t} />;
}
