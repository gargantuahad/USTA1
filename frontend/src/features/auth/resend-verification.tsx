"use client";

import { useMutation } from "@tanstack/react-query";

import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { Button } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";

export function ResendVerification({ email }: { email: string }) {
  const { t, lang } = useI18n();
  const resend = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/auth/resend-verification", { body: { email, lang } }), t.common.error),
  });
  return (
    <div className="space-y-2">
      <Button type="button" variant="outline" className="w-full" onClick={() => resend.mutate()} disabled={resend.isPending || resend.isSuccess}>
        {t.auth.resend}
      </Button>
      {resend.isSuccess ? <FormMessage tone="success">{t.auth.resent}</FormMessage> : null}
      <FormMessage>{errorText(resend.error, t)}</FormMessage>
    </div>
  );
}
