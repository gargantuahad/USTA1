"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { GigImage } from "@/entities/gig";
import { OrderStatusBadge } from "@/entities/order";
import { RequireAuth, useSession } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Skeleton } from "@/shared/ui/skeleton";

type Side = "buyer" | "seller";

function OrderList() {
  const { t, lang, href } = useI18n();
  const session = useSession();
  const [side, setSide] = useState<Side>(session.user?.role === "seller" ? "seller" : "buyer");
  const [page, setPage] = useState(1);
  const orders = useQuery({
    queryKey: ["orders", side, page],
    queryFn: async () => unwrap(await api.GET("/api/v1/orders", { params: { query: { role: side, page, limit: 20 } } })),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t.orders.title}</h1>
      <div role="tablist" className="bg-muted inline-flex gap-1 rounded-lg p-1">
        {(["buyer", "seller"] as const).map((value) => (
          <button
            key={value}
            role="tab"
            aria-selected={side === value}
            onClick={() => {
              setSide(value);
              setPage(1);
            }}
            className={cn("rounded-md px-3 py-1 text-sm", side === value ? "bg-background font-medium shadow-sm" : "text-muted-foreground")}
          >
            {value === "buyer" ? t.orders.asBuyer : t.orders.asSeller}
          </button>
        ))}
      </div>
      {orders.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : orders.isError ? (
        <p role="alert" className="text-destructive">{errorText(orders.error, t)}</p>
      ) : orders.data.items.length ? (
        <>
          <ul className="divide-y rounded-xl border">
            {orders.data.items.map((order) => (
              <li key={order.id}>
                <Link href={href(`/orders/${order.id}`)} className="hover:bg-muted/50 flex items-center gap-3 p-3">
                  <GigImage src={order.gig_image} alt="" className="size-14 shrink-0 rounded-lg" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{order.gig_title}</p>
                    <p className="text-muted-foreground text-sm">
                      {fmt(t.orders.order, { id: order.id })} · {side === "buyer" ? order.seller_name : order.buyer_name} · {formatDate(order.created_at, lang)}
                    </p>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <span className="font-semibold">{formatMoney(order.amount, order.currency, lang)}</span>
                    <OrderStatusBadge status={order.status} t={t} />
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          {orders.data.total_pages > 1 ? (
            <div className="flex items-center justify-center gap-3">
              <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t.common.prev}</Button>
              <span className="text-muted-foreground text-sm">{fmt(t.common.page, { page, total: orders.data.total_pages })}</span>
              <Button variant="outline" disabled={page >= orders.data.total_pages} onClick={() => setPage(page + 1)}>{t.common.next}</Button>
            </div>
          ) : null}
        </>
      ) : (
        <p className="text-muted-foreground py-12 text-center">{t.orders.empty}</p>
      )}
    </div>
  );
}

export function OrdersPage() {
  return (
    <RequireAuth>
      <OrderList />
    </RequireAuth>
  );
}
