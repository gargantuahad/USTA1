"use client";

import { useMutation } from "@tanstack/react-query";
import { CheckIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, useState } from "react";

import { useSession } from "@/entities/session";
import { api, unwrap, type Gig } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatMoney } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";
import { Button, buttonVariants } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Textarea } from "@/shared/ui/textarea";
import { CURRENCY } from "@/shared/config/market";

/** Package picker and the order button: creates the order, opens the provider's checkout. */
export function OrderPanel({ gig }: { gig: Gig }) {
  const { t, lang, href } = useI18n();
  const session = useSession();
  const pathname = usePathname();
  const packages = gig.packages.filter((pkg) => pkg.is_active !== false).sort((a, b) => a.sort_order - b.sort_order);
  const [selectedId, setSelectedId] = useState(packages[0]?.id);
  const [requirements, setRequirements] = useState("");
  // One key per attempt: a double click or a retried request creates one order, not two.
  const idempotencyKey = useRef<string | null>(null);
  const selected = packages.find((pkg) => pkg.id === selectedId);
  const typeLabel = { basic: t.gig.basic, standard: t.gig.standard, premium: t.gig.premium };

  const order = useMutation({
    mutationFn: async () => {
      if (!selected) throw new Error(t.common.error);
      idempotencyKey.current ??= crypto.randomUUID();
      const created = unwrap(
        await api.POST("/api/v1/orders", {
          params: { header: { "Idempotency-Key": idempotencyKey.current } },
          body: { gig_id: gig.id, package_id: selected.id, requirements: requirements.trim() || null },
        }),
        t.common.error,
      );
      const checkout = unwrap(
        await api.POST("/api/v1/orders/{order_id}/checkout", { params: { path: { order_id: created.id } } }),
        t.common.error,
      );
      return { orderId: created.id, url: checkout.checkout_url };
    },
    onSuccess: ({ orderId, url }) => {
      window.location.assign(url ?? href(`/orders/${orderId}`));
    },
    onError: () => {
      idempotencyKey.current = null;
    },
  });

  if (!packages.length) return null;
  const own = session.user?.id === gig.seller_id;

  return (
    <section aria-labelledby="packages-title" className="rounded-xl border p-4">
      <h2 id="packages-title" className="mb-3 font-semibold">{t.gig.packages}</h2>
      <div role="radiogroup" aria-labelledby="packages-title" className="mb-4 grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
        {packages.map((pkg) => (
          <button
            key={pkg.id}
            type="button"
            role="radio"
            aria-checked={pkg.id === selectedId}
            onClick={() => setSelectedId(pkg.id)}
            className={cn("rounded-md px-2 py-1.5 text-sm", pkg.id === selectedId ? "bg-background font-medium shadow-sm" : "text-muted-foreground")}
          >
            {typeLabel[pkg.type]}
          </button>
        ))}
      </div>
      {selected ? (
        <div className="space-y-3">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className="font-medium">{selected.title}</h3>
            <span className="text-lg font-semibold">{formatMoney(selected.price, selected.currency ?? CURRENCY, lang)}</span>
          </div>
          <p className="text-muted-foreground text-sm whitespace-pre-line">{selected.description}</p>
          <p className="text-sm">
            {fmt(t.gig.deliveryIn, { days: selected.delivery_time_days })} · {fmt(t.gig.revisions, { count: selected.revisions ?? 0 })}
          </p>
          {selected.features?.length ? (
            <ul className="space-y-1 text-sm">
              {selected.features.map((feature) => (
                <li key={String(feature)} className="flex gap-2">
                  <CheckIcon className="text-primary mt-0.5 size-4 shrink-0" aria-hidden />
                  {String(feature)}
                </li>
              ))}
            </ul>
          ) : null}

          {own ? (
            <FormMessage tone="info">{t.gig.ownGig}</FormMessage>
          ) : session.status === "anonymous" ? (
            <Link href={`${href("/login")}?next=${encodeURIComponent(pathname)}`} className={buttonVariants({ className: "w-full" })}>
              {t.gig.signInToOrder}
            </Link>
          ) : session.status === "authenticated" ? (
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                order.mutate();
              }}
            >
              <Field label={t.gig.requirementsLabel} htmlFor="order-requirements" hint={gig.requirements ?? undefined}>
                <Textarea
                  id="order-requirements"
                  value={requirements}
                  onChange={(event) => setRequirements(event.target.value)}
                  placeholder={t.gig.requirementsPlaceholder}
                  maxLength={5000}
                />
              </Field>
              <FormMessage>{errorText(order.error, t)}</FormMessage>
              <Button type="submit" className="w-full" size="lg" disabled={order.isPending}>
                {fmt(t.gig.order, { price: formatMoney(selected.price, selected.currency ?? CURRENCY, lang) })}
              </Button>
              <p className="text-muted-foreground text-xs">{t.orders.payHint}</p>
            </form>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
