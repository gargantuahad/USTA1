import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginForm } from "@/features/auth";
import { getDictionary, isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/login">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.auth.loginTitle, robots: { index: false } };
}

export default function Page() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
