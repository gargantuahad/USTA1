"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { formatDate } from "@/shared/lib/dates";
import { errorText } from "@/shared/lib/error-text";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";

const KEY = ["admin", "errors"];

export function ErrorsTab() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const errors = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/errors", { params: { query: { limit: 50 } } }), t.common.error),
  });
  const dismiss = useMutation({
    mutationFn: async (id: number) =>
      unwrap(await api.DELETE("/api/v1/admin/errors/{error_id}", { params: { path: { error_id: id } } }), t.common.error),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
  if (errors.isPending) return <Skeleton className="h-40 w-full" />;
  if (errors.isError) return <FormMessage>{errorText(errors.error, t)}</FormMessage>;
  if (!errors.data.items.length) return <p className="text-muted-foreground py-8 text-center">{t.admin.errorLog.empty}</p>;
  const sources: Record<string, string> = t.admin.errorLog.sources;
  return (
    <div className="space-y-3">
      <FormMessage>{errorText(dismiss.error, t)}</FormMessage>
      <ul className="divide-y rounded-xl border">
        {errors.data.items.map((error) => (
          <li key={error.id} className="flex flex-wrap items-start gap-3 p-3 text-sm">
            <Badge variant="outline">{sources[error.source] ?? error.source}</Badge>
            <div className="min-w-0 flex-1">
              <p className="font-medium break-words">{error.message}</p>
              <p className="text-muted-foreground font-mono text-xs break-all">{error.location}</p>
              <p className="text-muted-foreground text-xs">
                {fmt(t.admin.errorLog.seen, { count: error.count, date: formatDate(error.last_seen_at, lang, true) })} · {error.release.slice(0, 7)}
              </p>
            </div>
            <Button size="sm" variant="outline" disabled={dismiss.isPending} onClick={() => dismiss.mutate(error.id)}>{t.admin.errorLog.fixed}</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
