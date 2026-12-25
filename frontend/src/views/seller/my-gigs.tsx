"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { GigStatusBadge } from "@/entities/gig";
import { RequireAuth } from "@/entities/session";
import { api, unwrap, type GigStatus } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatMoney } from "@/shared/lib/money";
import { Button, buttonVariants } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";
import { CURRENCY } from "@/shared/config/market";

const KEY = ["gigs", "mine"];

/** What the seller may ask for next, per status (the API's SELLER_GIG_TRANSITIONS). */
const NEXT: Partial<Record<GigStatus, GigStatus[]>> = {
  draft: ["pending_review"],
  rejected: ["pending_review"],
  active: ["paused"],
  paused: ["active"],
};

function MyGigs() {
  const { t, lang, href } = useI18n();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const gigs = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/v1/gigs/mine", { params: { query: { limit: 100 } } })),
  });
  const setStatus = useMutation({
    mutationFn: async ({ id, status }: { id: number; status: GigStatus }) =>
      unwrap(await api.PATCH("/api/v1/gigs/{gig_id}/status", { params: { path: { gig_id: id } }, body: { status } }), t.common.error),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
  const actionLabel: Partial<Record<GigStatus, string>> = {
    pending_review: t.seller.submit,
    paused: t.seller.pause,
    active: t.seller.resume,
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">{t.seller.myGigs}</h1>
        <Link href={href("/seller/gigs/new")} className={buttonVariants()}>{t.seller.newGig}</Link>
      </div>
      {params.get("created") ? <FormMessage tone="success">{t.seller.form.created}</FormMessage> : null}
      {params.get("saved") ? <FormMessage tone="success">{t.seller.savedGig}</FormMessage> : null}
      <FormMessage>{errorText(setStatus.error, t)}</FormMessage>
      {gigs.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : gigs.data?.items.length ? (
        <ul className="divide-y rounded-xl border">
          {gigs.data.items.map((gig) => (
            <li key={gig.id} className="flex flex-wrap items-center gap-3 p-3">
              <div className="min-w-0 flex-1 basis-full sm:basis-0">
                <Link href={href(`/gigs/${gig.id}`)} className="font-medium hover:underline">{gig.title}</Link>
                <p className="text-muted-foreground text-sm">
                  {gig.min_price != null ? fmt(t.common.from, { price: formatMoney(gig.min_price, gig.currency ?? CURRENCY, lang) }) : null}
                </p>
                {gig.status === "rejected" && gig.rejection_reason ? (
                  <p className="text-destructive text-sm">{fmt(t.seller.rejectedReason, { reason: gig.rejection_reason })}</p>
                ) : null}
              </div>
              <GigStatusBadge status={gig.status} t={t} />
              <Link href={href(`/seller/gigs/${gig.id}/edit`)} className={buttonVariants({ variant: "ghost", size: "sm" })}>
                {t.seller.edit}
                <span className="sr-only">: {gig.title}</span>
              </Link>
              {(NEXT[gig.status] ?? []).map((status) => (
                <Button key={status} size="sm" variant="outline" disabled={setStatus.isPending} onClick={() => setStatus.mutate({ id: gig.id, status })}>
                  {actionLabel[status]}
                </Button>
              ))}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground py-12 text-center">{t.seller.noGigs}</p>
      )}
    </div>
  );
}

export function MyGigsPage() {
  return (
    <RequireAuth roles={["seller"]}>
      <MyGigs />
    </RequireAuth>
  );
}
