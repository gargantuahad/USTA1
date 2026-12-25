"use client";

import { fmt, useI18n } from "@/shared/i18n";
import { Button } from "@/shared/ui/button";

/** Previous and next, for the admin lists. */
export function Pager({ page, totalPages, onChange }: { page: number; totalPages: number; onChange: (page: number) => void }) {
  const { t } = useI18n();
  if (totalPages <= 1) return null;
  return (
    <div className="flex items-center justify-center gap-3 text-sm">
      <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onChange(page - 1)}>{t.common.prev}</Button>
      <span className="text-muted-foreground">{fmt(t.common.page, { page, total: totalPages })}</span>
      <Button size="sm" variant="outline" disabled={page >= totalPages} onClick={() => onChange(page + 1)}>{t.common.next}</Button>
    </div>
  );
}
