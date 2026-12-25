"use client";

import { useQuery } from "@tanstack/react-query";

import { RequireAuth } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";
import { Badge } from "@/shared/ui/badge";
import { Card } from "@/shared/ui/card";
import { Skeleton } from "@/shared/ui/skeleton";

function Earnings() {
  const { t, lang } = useI18n();
  const e = t.seller.earnings;
  const balance = useQuery({ queryKey: ["balance"], queryFn: async () => unwrap(await api.GET("/api/v1/payments/balance")) });
  const payouts = useQuery({
    queryKey: ["payouts"],
    queryFn: async () => unwrap(await api.GET("/api/v1/payments/payouts", { params: { query: { limit: 50 } } })),
  });

  const tiles = balance.data
    ? ([
        [e.available, balance.data.available],
        [e.onHold, balance.data.on_hold],
        [e.inEscrow, balance.data.in_escrow],
        [e.pendingPayouts, balance.data.pending_payouts],
        [e.paidOut, balance.data.paid_out],
      ] as const)
    : [];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{e.title}</h1>
      {balance.isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : balance.isError ? (
        <p role="alert" className="text-destructive">{errorText(balance.error, t)}</p>
      ) : (
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {tiles.map(([label, amount]) => (
            // dt and dd sit directly in the card: a <dl> may only wrap them in one <div>.
            <Card key={label} className="gap-1 px-(--card-spacing)">
              <dt className="text-muted-foreground text-xs">{label}</dt>
              <dd className="text-lg font-semibold">{formatMoney(amount, balance.data.currency, lang)}</dd>
            </Card>
          ))}
        </dl>
      )}
      <p className="text-muted-foreground text-sm">{e.holdHint}</p>
      <section aria-labelledby="payouts-title">
        <h2 id="payouts-title" className="mb-2 text-lg font-semibold">{e.payouts}</h2>
        {payouts.data?.items.length ? (
          <ul className="divide-y rounded-xl border">
            {payouts.data.items.map((payout) => (
              <li key={payout.id} className="flex items-center justify-between gap-3 p-3 text-sm">
                <span>{formatDate(payout.paid_at ?? payout.created_at, lang)}</span>
                <span className="font-medium">{formatMoney(payout.amount, payout.currency, lang)}</span>
                <Badge variant={payout.status === "failed" ? "destructive" : payout.status === "paid" ? "secondary" : "outline"}>
                  {e.payoutStatus[payout.status]}
                </Badge>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground text-sm">{e.noPayouts}</p>
        )}
      </section>
    </div>
  );
}

export function EarningsPage() {
  return (
    <RequireAuth roles={["seller"]}>
      <Earnings />
    </RequireAuth>
  );
}
