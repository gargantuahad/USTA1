"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";

import { api, unwrap } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatDate } from "@/shared/lib/dates";
import { Button } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";
import { ReasonAction } from "@/shared/ui/reason-action";
import { Skeleton } from "@/shared/ui/skeleton";

const KEY = ["admin", "moderation"];

export function ModerationTab() {
  const { t, lang, href } = useI18n();
  const queryClient = useQueryClient();
  const queue = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/gigs/moderation", { params: { query: { limit: 50 } } })),
  });
  const decide = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason?: string }) => {
      const path = { params: { path: { gig_id: id } } };
      return reason === undefined
        ? unwrap(await api.POST("/api/v1/admin/gigs/{gig_id}/approve", path), t.common.error)
        : unwrap(await api.POST("/api/v1/admin/gigs/{gig_id}/reject", { ...path, body: { reason } }), t.common.error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });

  if (queue.isPending) return <Skeleton className="h-40 w-full" />;
  return (
    <div className="space-y-3">
      <FormMessage>{errorText(decide.error ?? queue.error, t)}</FormMessage>
      {queue.data?.items.length ? (
        <ul className="divide-y rounded-xl border">
          {queue.data.items.map((gig) => (
            <li key={gig.id} className="flex flex-wrap items-center gap-3 p-3">
              <div className="min-w-0 flex-1">
                <Link href={href(`/gigs/${gig.id}`)} target="_blank" className="font-medium hover:underline">{gig.title}</Link>
                <p className="text-muted-foreground text-sm">
                  {fmt(t.admin.by, { name: gig.seller.full_name })} · {formatDate(gig.created_at, lang)}
                </p>
              </div>
              <Button size="sm" onClick={() => decide.mutate({ id: gig.id })} disabled={decide.isPending}>{t.admin.approve}</Button>
              <ReasonAction label={t.admin.reject} reasonLabel={t.admin.rejectReason} disabled={decide.isPending} onConfirm={(reason) => decide.mutate({ id: gig.id, reason })} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground py-8 text-center">{t.admin.emptyQueue}</p>
      )}
    </div>
  );
}
