import type { Metadata } from "next";
import { NewGigPage } from "@/views/seller";
import { getDictionary, isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/seller/gigs/new">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.seller.newGig, robots: { index: false } };
}

export default function Page() {
  return <NewGigPage />;
}
