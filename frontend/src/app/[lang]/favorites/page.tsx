import type { Metadata } from "next";
import { Suspense } from "react";


import { getDictionary, isLocale } from "@/shared/i18n";
import { FavoritesPage } from "@/views/favorites";

/** Signed-in pages: rendered in the browser, never indexed. */
export async function generateMetadata({ params }: PageProps<"/[lang]/favorites">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.favorites.title, robots: { index: false } };
}

export default function Page() {
  return (
    <Suspense>
      <FavoritesPage />
    </Suspense>
  );
}
