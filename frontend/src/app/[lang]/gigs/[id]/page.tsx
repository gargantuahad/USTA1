import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { isLocale } from "@/shared/i18n";
import { GigPage, gigMetadata } from "@/views/gig";

export async function generateMetadata({ params }: PageProps<"/[lang]/gigs/[id]">): Promise<Metadata> {
  const { lang, id } = await params;
  return isLocale(lang) ? gigMetadata(lang, id) : {};
}

export default async function Page({ params }: PageProps<"/[lang]/gigs/[id]">) {
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  return <GigPage lang={lang} rawId={id} />;
}
