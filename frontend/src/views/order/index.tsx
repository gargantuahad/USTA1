"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { OrderStatusBadge } from "@/entities/order";
import { RequireAuth, useSession } from "@/entities/session";
import { LeaveReview } from "@/features/leave-review";
import { OrderActions, orderKey } from "@/features/order-actions";
import { api, unwrap, type Order } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";
import { OrderChat } from "@/widgets/order-chat";

/** The reason the API gives when it cancels an order nobody paid for. */
const NOT_PAID_IN_TIME = "Not paid in time";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1.5 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{children}</dd>
    </div>
  );
}

function OrderView({ orderId }: { orderId: number }) {
  const { t, lang, href } = useI18n();
  const session = useSession();
  const order = useQuery({
    queryKey: orderKey(orderId),
    queryFn: async () => unwrap(await api.GET("/api/v1/orders/{order_id}", { params: { path: { order_id: orderId } } })),
    // Right after checkout the provider's webhook may still be on its way: ask for a minute.
    refetchInterval: (query) =>
      (query.state.data as Order | undefined)?.status === "pending_payment" && query.state.dataUpdateCount < 20 ? 3_000 : false,
  });

  if (order.isPending) return <Skeleton className="h-96 w-full" />;
  if (order.isError) return <p role="alert" className="text-destructive py-12 text-center">{errorText(order.error, t)}</p>;
  const data = order.data;
  const userId = session.user?.id ?? 0;
  const side = data.buyer_id === userId ? "buyer" : data.seller_id === userId ? "seller" : null;
  const money = (amount: number) => formatMoney(amount, data.currency, lang);

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
      <div className="min-w-0 space-y-4">
        <header className="space-y-1">
          <p className="text-muted-foreground text-sm">{fmt(t.orders.order, { id: data.id })}</p>
          <h1 className="text-2xl font-semibold">
            <Link href={href(`/gigs/${data.gig_id}`)} className="hover:underline">{data.gig.title}</Link>
          </h1>
          <div className="flex flex-wrap items-center gap-2">
            <OrderStatusBadge status={data.status} t={t} />
            <span className="text-muted-foreground text-sm">{t.orders.escrow[data.escrow_status]}</span>
          </div>
        </header>
        {data.status === "pending_payment" && side === "buyer" ? <FormMessage tone="info">{t.orders.unpaidHint}</FormMessage> : null}
        {data.cancellation_reason ? (
          <FormMessage tone="info">
            {data.cancellation_reason === NOT_PAID_IN_TIME ? t.orders.notPaidInTime : data.cancellation_reason}
          </FormMessage>
        ) : null}
        {side ? <OrderActions order={data} side={side} /> : null}
        {data.status === "completed" && side === "buyer" ? <LeaveReview orderId={data.id} /> : null}
        {data.requirements ? (
          <section className="rounded-xl border p-4">
            <h2 className="mb-1 font-semibold">{t.orders.requirements}</h2>
            <p className="text-sm whitespace-pre-line">{data.requirements}</p>
          </section>
        ) : null}
        {side ? <OrderChat order={data} userId={userId} /> : null}
      </div>
      <aside className="lg:sticky lg:top-20 lg:self-start">
        <dl className="divide-y rounded-xl border px-4 py-2">
          <Row label={t.orders.package}>{data.package.title}</Row>
          <Row label={t.orders.amount}>{money(data.amount)}</Row>
          {side === "seller" ? (
            <>
              <Row label={t.orders.fee}>{money(data.platform_fee)}</Row>
              <Row label={t.orders.sellerGets}>{money(data.seller_amount)}</Row>
            </>
          ) : null}
          <Row label={t.orders.buyer}>{data.buyer.full_name}</Row>
          <Row label={t.orders.seller}>{data.seller.full_name}</Row>
          <Row label={t.orders.created}>{formatDate(data.created_at, lang, true)}</Row>
          {data.delivery_deadline ? <Row label={t.orders.deadline}>{formatDate(data.delivery_deadline, lang, true)}</Row> : null}
          <Row label={t.orders.revisionsLabel}>{`${data.revision_count} / ${data.max_revisions}`}</Row>
        </dl>
      </aside>
    </div>
  );
}

export function OrderPage({ rawId }: { rawId: string }) {
  const id = Number(rawId);
  return <RequireAuth>{Number.isInteger(id) && id > 0 ? <OrderView orderId={id} /> : null}</RequireAuth>;
}
