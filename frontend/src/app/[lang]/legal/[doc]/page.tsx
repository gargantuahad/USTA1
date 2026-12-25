import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { infoMetadata, isLegalDoc, LegalPage } from "@/views/info";
import { isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/legal/[doc]">): Promise<Metadata> {
  const { lang, doc } = await params;
  return isLocale(lang) && isLegalDoc(doc) ? infoMetadata(lang, doc) : {};
}

export default async function Page({ params }: PageProps<"/[lang]/legal/[doc]">) {
  const { lang, doc } = await params;
  if (!isLocale(lang) || !isLegalDoc(doc)) notFound();
  return <LegalPage lang={lang} doc={doc} />;
}
