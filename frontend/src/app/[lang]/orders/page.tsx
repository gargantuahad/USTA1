import type { Metadata } from "next";
import { Suspense } from "react";


import { getDictionary, isLocale } from "@/shared/i18n";
import { OrdersPage } from "@/views/orders";

/** Signed-in pages: rendered in the browser, never indexed. */
export async function generateMetadata({ params }: PageProps<"/[lang]/orders">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.orders.title, robots: { index: false } };
}

export default function Page() {
  return (
    <Suspense>
      <OrdersPage />
    </Suspense>
  );
}
