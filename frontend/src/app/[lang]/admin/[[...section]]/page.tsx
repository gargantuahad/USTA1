import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ADMIN_SECTIONS, AdminPage, type AdminSection } from "@/views/admin";
import { getDictionary, isLocale } from "@/shared/i18n";

export async function generateMetadata({ params }: PageProps<"/[lang]/admin/[[...section]]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = getDictionary(lang);
  return { title: t.admin.title, robots: { index: false } };
}

export default async function Page({ params }: PageProps<"/[lang]/admin/[[...section]]">) {
  const { section } = await params;
  const name = section?.[0] ?? "moderation";
  // Notifications link to /admin/disputes/<id>: the disputes tab lists every open dispute.
  if (!(ADMIN_SECTIONS as readonly string[]).includes(name)) notFound();
  return <AdminPage section={name as AdminSection} />;
}
