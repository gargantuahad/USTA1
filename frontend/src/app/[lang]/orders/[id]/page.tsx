import type { Metadata } from "next";

import { getDictionary, isLocale } from "@/shared/i18n";
import { OrderPage } from "@/views/order";

/** Signed-in pages: rendered in the browser, never indexed. */
export async function generateMetadata({ params }: PageProps<"/[lang]/orders/[id]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.orders.title, robots: { index: false } };
}

export default async function Page({ params }: PageProps<"/[lang]/orders/[id]">) {
  const { id } = await params;
  return <OrderPage rawId={id} />;
}
