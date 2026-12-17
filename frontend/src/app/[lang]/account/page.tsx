import type { Metadata } from "next";
import { Suspense } from "react";


import { getDictionary, isLocale } from "@/shared/i18n";
import { AccountPage } from "@/views/account";

/** Signed-in pages: rendered in the browser, never indexed. */
export async function generateMetadata({ params }: PageProps<"/[lang]/account">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.account.title, robots: { index: false } };
}

export default function Page() {
  return (
    <Suspense>
      <AccountPage />
    </Suspense>
  );
}
