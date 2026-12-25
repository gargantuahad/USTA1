import type { Metadata } from "next";
import { EditGigPage } from "@/views/seller";
import { getDictionary, isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/seller/gigs/[id]/edit">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.seller.editGig, robots: { index: false } };
}

export default async function Page({ params }: PageProps<"/[lang]/seller/gigs/[id]/edit">) {
  const { id } = await params;
  return <EditGigPage rawId={id} />;
}
