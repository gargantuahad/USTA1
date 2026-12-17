"use client";

import Link from "next/link";

import { useI18n } from "@/shared/i18n";
import { buttonVariants } from "@/shared/ui/button";

export default function NotFound() {
  const { t, href } = useI18n();
  return (
    <div className="flex flex-col items-center gap-3 py-24 text-center">
      <h1 className="text-2xl font-semibold">{t.common.notFound}</h1>
      <p className="text-muted-foreground max-w-md">{t.common.notFoundHint}</p>
      <Link href={href("/")} className={buttonVariants()}>
        {t.common.toHome}
      </Link>
    </div>
  );
}
