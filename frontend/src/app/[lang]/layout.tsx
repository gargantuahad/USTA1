import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { notFound } from "next/navigation";

import { getDictionary, I18nProvider, isLocale, LOCALES } from "@/shared/i18n";
import { SITE_URL } from "@/shared/config/env";
import { Footer } from "@/widgets/footer";
import { Header } from "@/widgets/header";

import "../globals.css";
import { Providers } from "../providers";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin", "cyrillic", "cyrillic-ext"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin", "cyrillic"] });

export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return {
    metadataBase: new URL(SITE_URL),
    title: { default: t.meta.title, template: `%s · Usta` },
    description: t.meta.description,
    alternates: { languages: Object.fromEntries(LOCALES.map((code) => [code, `/${code}`])) },
    openGraph: { siteName: "Usta", locale: lang, type: "website" },
  };
}

export default async function LangLayout({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = getDictionary(lang);

  return (
    <html lang={lang} className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      {/* Browser extensions (Grammarly etc.) add attributes to <body> before React loads. */}
      <body className="flex min-h-full flex-col" suppressHydrationWarning>
        <I18nProvider lang={lang} dictionary={t}>
          <Providers>
            <Header />
            <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">{children}</main>
            <Footer t={t} lang={lang} />
          </Providers>
        </I18nProvider>
      </body>
    </html>
  );
}
