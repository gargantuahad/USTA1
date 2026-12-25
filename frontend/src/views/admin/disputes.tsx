"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { api, unwrap, type Schemas } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { currencyUnit, formatMoney, parseMoney } from "@/shared/lib/money";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { NativeSelect } from "@/shared/ui/native-select";
import { Skeleton } from "@/shared/ui/skeleton";
import { Textarea } from "@/shared/ui/textarea";

type Dispute = Schemas["DisputeResponse"];
type Outcome = Schemas["DisputeOutcome"];
const KEY = ["admin", "disputes"];

function ResolveForm({ dispute }: { dispute: Dispute }) {
  const { t, lang } = useI18n();
  const amountLabel = fmt(t.admin.refundAmount, { currency: currencyUnit(lang, dispute.order.currency) });
  const queryClient = useQueryClient();
  const [outcome, setOutcome] = useState<Outcome>("refund");
  const [amount, setAmount] = useState("");
  const [resolution, setResolution] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const resolve = useMutation({
    mutationFn: async (body: Schemas["DisputeResolution"]) =>
      unwrap(
        await api.POST("/api/v1/admin/disputes/{dispute_id}/resolve", { params: { path: { dispute_id: dispute.id } }, body }),
        t.common.error,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });

  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        setProblem(null);
        const refund = outcome === "partial" ? parseMoney(amount) : null;
        if (outcome === "partial" && (refund === null || refund <= 0 || refund >= dispute.order.amount)) {
          setProblem(`${amountLabel}: 0 – ${formatMoney(dispute.order.amount, dispute.order.currency, lang)}`);
          return;
        }
        resolve.mutate({ outcome, resolution: resolution.trim(), refund_amount: refund });
      }}
    >
      <Field label={t.admin.outcome} htmlFor={`outcome-${dispute.id}`}>
        <NativeSelect id={`outcome-${dispute.id}`} value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome)}>
          <option value="refund">{t.admin.outcomeRefund}</option>
          <option value="release">{t.admin.outcomeRelease}</option>
          <option value="partial">{t.admin.outcomePartial}</option>
        </NativeSelect>
      </Field>
      {outcome === "partial" ? (
        <Field label={amountLabel} htmlFor={`amount-${dispute.id}`}>
          <Input id={`amount-${dispute.id}`} inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Field>
      ) : (
        <span />
      )}
      <Field label={t.admin.resolution} htmlFor={`resolution-${dispute.id}`} className="sm:col-span-2">
        <Textarea id={`resolution-${dispute.id}`} required maxLength={2000} value={resolution} onChange={(e) => setResolution(e.target.value)} />
      </Field>
      <div className="sm:col-span-2">
        <FormMessage>{problem ?? errorText(resolve.error, t)}</FormMessage>
        <Button type="submit" disabled={resolve.isPending}>{t.admin.resolve}</Button>
      </div>
    </form>
  );
}

export function DisputesTab() {
  const { t, lang, href } = useI18n();
  const disputes = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/disputes", { params: { query: { status: "open", limit: 50 } } })),
  });
  if (disputes.isPending) return <Skeleton className="h-40 w-full" />;
  if (disputes.isError) return <FormMessage>{errorText(disputes.error, t)}</FormMessage>;
  if (!disputes.data.items.length) return <p className="text-muted-foreground py-8 text-center">{t.admin.noDisputes}</p>;
  return (
    <ul className="space-y-4">
      {disputes.data.items.map((dispute) => (
        <li key={dispute.id} id={`dispute-${dispute.id}`} className="space-y-3 rounded-xl border p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <Link href={href(`/orders/${dispute.order_id}`)} className="font-medium hover:underline">
              {fmt(t.orders.order, { id: dispute.order_id })} · {dispute.order.gig.title}
            </Link>
            <span className="font-semibold">{formatMoney(dispute.order.amount, dispute.order.currency, lang)}</span>
          </div>
          <p className="text-muted-foreground text-sm">
            {t.orders.buyer}: {dispute.order.buyer.full_name} · {t.orders.seller}: {dispute.order.seller.full_name}
          </p>
          <p className="bg-muted rounded-lg p-3 text-sm whitespace-pre-line">{dispute.reason}</p>
          <ResolveForm dispute={dispute} />
        </li>
      ))}
    </ul>
  );
}
