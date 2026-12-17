"use client";

import { useEffect } from "react";

import { useI18n } from "@/shared/i18n";
import { Button } from "@/shared/ui/button";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  const { t } = useI18n();
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div role="alert" className="flex flex-col items-center gap-3 py-24 text-center">
      <h1 className="text-2xl font-semibold">{t.common.error}</h1>
      <Button onClick={() => retry()}>{t.common.retry}</Button>
    </div>
  );
}
