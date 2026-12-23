import type { MetadataRoute } from "next";

import { SITE_URL } from "@/shared/config/env";

export const dynamic = "force-dynamic";

const PRIVATE = ["orders", "account", "admin", "seller", "checkout", "notifications", "favorites", "login", "register", "verify-email", "forgot-password", "reset-password"];

/** Only the production site is indexed (ALLOW_INDEXING=true); staging and local say no. */
export default function robots(): MetadataRoute.Robots {
  if (process.env.ALLOW_INDEXING !== "true") {
    return { rules: { userAgent: "*", disallow: "/" } };
  }
  return {
    rules: { userAgent: "*", allow: "/", disallow: PRIVATE.map((path) => `/*/${path}`) },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
