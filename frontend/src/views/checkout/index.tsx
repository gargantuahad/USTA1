"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";

import { RequireAuth } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { safeRedirect } from "@/shared/lib/safe-redirect";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card";
import { FormMessage } from "@/shared/ui/field";

/** Where a return URL from the API points to on this site, if anywhere. */
function returnPath(raw: string | null, fallback: string): string {
  if (!raw) return fallback;
  try {
    const url = new URL(raw, window.location.origin);
    return url.origin === window.location.origin ? safeRedirect(url.pathname + url.search, fallback) : fallback;
  } catch {
    return fallback;
  }
}

/** The fake provider's hosted payment page. A real provider replaces this with its own page. */
function FakeCheckout() {
  const { t, href } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const paymentId = params.get("payment") ?? "";
  const back = returnPath(params.get("return"), href("/orders"));

  const pay = useMutation({
    mutationFn: async (outcome: "succeeded" | "failed") =>
      unwrap(
        await api.POST("/api/v1/payments/fake/{provider_payment_id}", {
          params: { path: { provider_payment_id: paymentId } },
          body: { outcome },
        }),
        t.common.error,
      ),
    onSuccess: () => router.replace(back),
  });

  return (
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <CardTitle>
          <h1 className="text-xl font-semibold">{t.checkout.title}</h1>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <FormMessage tone="info">{t.checkout.fakeNotice}</FormMessage>
        {!paymentId ? (
          <FormMessage>{t.checkout.invalid}</FormMessage>
        ) : (
          <div className="flex flex-col gap-2">
            <Button size="lg" onClick={() => pay.mutate("succeeded")} disabled={pay.isPending}>{t.checkout.pay}</Button>
            <Button variant="outline" onClick={() => pay.mutate("failed")} disabled={pay.isPending}>{t.checkout.decline}</Button>
          </div>
        )}
        <FormMessage>{errorText(pay.error, t)}</FormMessage>
      </CardContent>
    </Card>
  );
}

export function FakeCheckoutPage() {
  return (
    <RequireAuth>
      <FakeCheckout />
    </RequireAuth>
  );
}
