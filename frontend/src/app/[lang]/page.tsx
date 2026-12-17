import { notFound } from "next/navigation";

import { isLocale } from "@/shared/i18n";
import { HomePage } from "@/views/home";

export default async function Page({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return <HomePage lang={lang} />;
}
