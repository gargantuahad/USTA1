"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ImageUploader } from "@/entities/media";
import { api, unwrap, type Order } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatMoney } from "@/shared/lib/money";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Textarea } from "@/shared/ui/textarea";

type Side = "buyer" | "seller";
type TextAction = "deliver" | "revision" | "dispute" | "cancel";

export const orderKey = (id: number) => ["order", id] as const;

async function runAction(order: Order, action: TextAction | "approve", text: string, attachments: string[], fallback: string) {
  const path = { params: { path: { order_id: order.id } } };
  switch (action) {
    case "approve":
      return unwrap(await api.POST("/api/v1/orders/{order_id}/approve", path), fallback);
    case "deliver":
      return unwrap(await api.POST("/api/v1/orders/{order_id}/deliver", { ...path, body: { delivery_message: text, attachments } }), fallback);
    case "revision":
      return unwrap(await api.POST("/api/v1/orders/{order_id}/revision", { ...path, body: { revision_message: text, attachments } }), fallback);
    case "dispute":
      return unwrap(await api.POST("/api/v1/orders/{order_id}/dispute", { ...path, body: { reason: text } }), fallback);
    case "cancel":
      return unwrap(await api.POST("/api/v1/orders/{order_id}/cancel", { ...path, body: { reason: text } }), fallback);
  }
}

/** Which buttons a side sees. Mirrors the API's transition table; the API still decides. */
export function availableActions(order: Order, side: Side, now = new Date()): (TextAction | "approve" | "pay")[] {
  const inProgress = ["active", "delivered", "revision"].includes(order.status);
  const late = !!order.delivery_deadline && new Date(order.delivery_deadline) < now;
  const actions: (TextAction | "approve" | "pay")[] = [];
  if (side === "buyer") {
    if (order.status === "pending_payment") actions.push("pay", "cancel");
    if (order.status === "delivered") {
      actions.push("approve");
      if (order.revision_count < order.max_revisions) actions.push("revision");
    }
    if (order.status === "active" && late) actions.push("cancel");
  } else {
    if (order.status === "active" || order.status === "revision") actions.push("deliver");
    if (order.status === "pending_payment" || order.status === "active") actions.push("cancel");
  }
  if (inProgress) actions.push("dispute");
  return actions;
}

export function OrderActions({ order, side }: { order: Order; side: Side }) {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState<TextAction | null>(null);
  const [text, setText] = useState("");
  const [images, setImages] = useState<string[]>([]);
  const actions = availableActions(order, side);

  const act = useMutation({
    mutationFn: (action: TextAction | "approve") => runAction(order, action, text.trim(), images, t.common.error),
    onSuccess: (updated) => {
      queryClient.setQueryData(orderKey(order.id), updated);
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      setOpen(null);
      setText("");
      setImages([]);
      void queryClient.invalidateQueries({ queryKey: [...orderKey(order.id), "messages"] });
    },
  });

  const pay = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/orders/{order_id}/checkout", { params: { path: { order_id: order.id } } }), t.common.error),
    onSuccess: (checkout) => {
      if (checkout.checkout_url) window.location.assign(checkout.checkout_url);
    },
  });

  if (!actions.length) return null;
  const labels: Record<TextAction, { button: string; field: string; hint?: string }> = {
    deliver: { button: t.orders.deliver, field: t.orders.deliveryMessage },
    revision: { button: t.orders.requestRevision, field: t.orders.revisionReason, hint: fmt(t.orders.revisionsUsed, { used: order.revision_count, max: order.max_revisions }) },
    dispute: { button: t.orders.dispute, field: t.orders.disputeReason, hint: t.orders.disputeHint },
    cancel: { button: t.orders.cancel, field: t.orders.cancelReason },
  };

  return (
    <section aria-label={t.orders.statusLabel} className="space-y-3 rounded-xl border p-4">
      <div className="flex flex-wrap gap-2">
        {actions.map((action) =>
          action === "pay" ? (
            <Button key={action} onClick={() => pay.mutate()} disabled={pay.isPending}>
              {fmt(t.orders.pay, { amount: formatMoney(order.amount, order.currency, lang) })}
            </Button>
          ) : action === "approve" ? (
            <Button key={action} onClick={() => act.mutate("approve")} disabled={act.isPending} title={t.orders.approveHint}>
              {t.orders.approve}
            </Button>
          ) : (
            <Button
              key={action}
              variant={action === "deliver" ? "default" : action === "dispute" || action === "cancel" ? "destructive" : "outline"}
              aria-expanded={open === action}
              onClick={() => setOpen(open === action ? null : action)}
            >
              {labels[action].button}
            </Button>
          ),
        )}
      </div>
      {actions.includes("pay") ? <p className="text-muted-foreground text-xs">{t.orders.payHint}</p> : null}
      {actions.includes("approve") ? <p className="text-muted-foreground text-xs">{t.orders.approveHint}</p> : null}
      {open ? (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            act.mutate(open);
          }}
        >
          <Field label={labels[open].field} htmlFor="order-action-text" hint={labels[open].hint}>
            <Textarea id="order-action-text" required maxLength={open === "cancel" ? 1000 : open === "dispute" ? 2000 : 5000} value={text} onChange={(e) => setText(e.target.value)} autoFocus />
          </Field>
          {open === "deliver" || open === "revision" ? (
            <Field label={`${t.orders.images} (${t.common.optional})`} htmlFor="order-action-images" hint={t.orders.filesHint}>
              <ImageUploader id="order-action-images" value={images} onChange={setImages} />
            </Field>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" disabled={act.isPending}>{t.common.confirm}</Button>
            <Button type="button" variant="ghost" onClick={() => setOpen(null)}>{t.common.cancel}</Button>
          </div>
        </form>
      ) : null}
      <FormMessage>{errorText(act.error ?? pay.error, t)}</FormMessage>
    </section>
  );
}
