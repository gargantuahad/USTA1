import type { Metadata } from "next";
import { Suspense } from "react";

import { MyGigsPage } from "@/views/seller";
import { getDictionary, isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/seller/gigs">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.seller.myGigs, robots: { index: false } };
}

export default function Page() {
  return (
    <Suspense>
      <MyGigsPage />
    </Suspense>
  );
}
