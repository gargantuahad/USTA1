import type { MetadataRoute } from "next";

import { serverApi } from "@/shared/api/server";
import { SITE_URL } from "@/shared/config/env";
import { localePath, LOCALES } from "@/shared/i18n";

// Built per request from the live catalogue, not at build time (the API is not reachable then).
export const dynamic = "force-dynamic";

const PAGE_SIZE = 100;
// One sitemap holds up to 50,000 URLs; split it with generateSitemaps() before the catalogue
// gets near that.
const MAX_PAGES = 50;

function entry(path: string, lastModified?: string): MetadataRoute.Sitemap[number] {
  return {
    url: `${SITE_URL}${localePath("ru", path)}`,
    lastModified,
    alternates: { languages: Object.fromEntries(LOCALES.map((lang) => [lang, `${SITE_URL}${localePath(lang, path)}`])) },
  };
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const entries = ["/", "/search", "/help", "/legal/terms", "/legal/refunds", "/legal/privacy"].map((path) => entry(path));
  for (let page = 1; page <= MAX_PAGES; page++) {
    const { data } = await serverApi.GET("/api/v1/gigs", { params: { query: { page, limit: PAGE_SIZE, sort_by: "newest" } } });
    if (!data) break;
    entries.push(...data.items.map((gig) => entry(`/gigs/${gig.id}`, gig.created_at)));
    if (page >= data.total_pages) break;
  }
  return entries;
}
