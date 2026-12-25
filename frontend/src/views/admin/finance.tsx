"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatMoney } from "@/shared/lib/money";
import { Button } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";
import { CURRENCY } from "@/shared/config/market";

export function FinanceTab() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const books = useQuery({ queryKey: ["admin", "reconcile"], queryFn: async () => unwrap(await api.GET("/api/v1/admin/finance/reconcile")) });
  const refunds = useQuery({
    queryKey: ["admin", "refunds"],
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/finance/refunds", { params: { query: { status: "failed", limit: 50 } } })),
  });
  const retry = useMutation({
    mutationFn: async (id: number) =>
      unwrap(await api.POST("/api/v1/admin/finance/refunds/{refund_id}/retry", { params: { path: { refund_id: id } } }), t.common.error),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });

  return (
    <div className="space-y-6">
      <section aria-labelledby="books-title" className="space-y-2">
        <h2 id="books-title" className="text-lg font-semibold">{t.admin.reconcile}</h2>
        {books.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : books.data ? (
          <>
            <FormMessage tone={books.data.ok ? "success" : "error"}>{books.data.ok ? t.admin.booksOk : t.admin.booksProblems}</FormMessage>
            {books.data.problems.length ? (
              <ul className="list-disc pl-5 text-sm">
                {books.data.problems.map((problem) => <li key={problem}>{problem}</li>)}
              </ul>
            ) : null}
            <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
              {Object.entries(books.data.balances).map(([account, amount]) => (
                <div key={account} className="flex justify-between gap-2 border-b py-1">
                  <dt className="text-muted-foreground font-mono text-xs">{account}</dt>
                  <dd>{formatMoney(amount, CURRENCY, lang)}</dd>
                </div>
              ))}
            </dl>
          </>
        ) : (
          <FormMessage>{errorText(books.error, t)}</FormMessage>
        )}
      </section>
      <section aria-labelledby="refunds-title" className="space-y-2">
        <h2 id="refunds-title" className="text-lg font-semibold">{t.admin.refunds}</h2>
        <FormMessage>{errorText(retry.error, t)}</FormMessage>
        {refunds.data?.items.length ? (
          <ul className="divide-y rounded-xl border">
            {refunds.data.items.map((refund) => (
              <li key={refund.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
                <span className="flex-1">
                  {fmt(t.orders.order, { id: refund.order_id })} · {formatMoney(refund.amount, refund.currency, lang)}
                  {refund.last_error ? <span className="text-muted-foreground block text-xs">{refund.last_error}</span> : null}
                </span>
                <Button size="sm" variant="outline" onClick={() => retry.mutate(refund.id)} disabled={retry.isPending}>{t.admin.retry}</Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground text-sm">{t.admin.noRefunds}</p>
        )}
      </section>
    </div>
  );
}
