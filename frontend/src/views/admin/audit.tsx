"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { formatDate } from "@/shared/lib/dates";
import { errorText } from "@/shared/lib/error-text";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";

import { Pager } from "./pager";

export function AuditTab() {
  const { t, lang } = useI18n();
  const [page, setPage] = useState(1);
  const log = useQuery({
    queryKey: ["admin", "audit", page],
    placeholderData: keepPreviousData,
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/audit", { params: { query: { page, limit: 50 } } }), t.common.error),
  });
  if (log.isPending) return <Skeleton className="h-40 w-full" />;
  if (log.isError) return <FormMessage>{errorText(log.error, t)}</FormMessage>;
  if (!log.data.items.length) return <p className="text-muted-foreground py-8 text-center">{t.admin.audit.empty}</p>;
  const actions: Record<string, string> = t.admin.audit.actions;
  return (
    <div className="space-y-4">
      <ul className="divide-y rounded-xl border">
        {log.data.items.map((entry) => (
          <li key={entry.id} className="p-3 text-sm">
            <p>
              <span className="font-medium">{entry.admin_name}</span>: {actions[entry.action] ?? entry.action} №{entry.target_id}
            </p>
            <p className="text-muted-foreground break-words">
              {Object.values(entry.details).filter((value) => typeof value === "string").join(" · ")}
            </p>
            <p className="text-muted-foreground text-xs">{formatDate(entry.created_at, lang, true)}</p>
          </li>
        ))}
      </ul>
      <Pager page={log.data.page} totalPages={log.data.total_pages} onChange={setPage} />
    </div>
  );
}
