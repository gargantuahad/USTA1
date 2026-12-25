import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { HelpPage, infoMetadata } from "@/views/info";
import { isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/help">): Promise<Metadata> {
  const { lang } = await params;
  return isLocale(lang) ? infoMetadata(lang, "help") : {};
}

export default async function Page({ params }: PageProps<"/[lang]/help">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return <HelpPage lang={lang} />;
}
