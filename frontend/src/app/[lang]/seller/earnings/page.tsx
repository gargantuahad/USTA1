import type { Metadata } from "next";
import { EarningsPage } from "@/views/seller";
import { getDictionary, isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/seller/earnings">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.seller.earnings.title, robots: { index: false } };
}

export default function Page() {
  return <EarningsPage />;
}
