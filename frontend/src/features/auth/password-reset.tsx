"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useSiteInfo } from "@/entities/site";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { Button, buttonVariants } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { AuthCard } from "./auth-card";

export function ForgotPasswordForm() {
  const { t, href, lang } = useI18n();
  const site = useSiteInfo();
  const [email, setEmail] = useState("");
  const submit = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/auth/forgot-password", { body: { email: email.trim(), lang } }), t.common.error),
  });
  return (
    <AuthCard title={t.auth.forgotTitle}>
      {site.data?.email_enabled === false ? (
        <>
          <FormMessage tone="info">{t.auth.emailOff}</FormMessage>
          <Link href={href("/help")} className={buttonVariants({ className: "w-full" })}>{t.auth.toHelp}</Link>
        </>
      ) : submit.isSuccess ? (
        <FormMessage tone="success">{t.auth.linkSent}</FormMessage>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            submit.mutate();
          }}
        >
          <p className="text-muted-foreground text-sm">{t.auth.forgotHint}</p>
          <Field label={t.auth.email} htmlFor="forgot-email">
            <Input id="forgot-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <FormMessage>{errorText(submit.error, t)}</FormMessage>
          <Button type="submit" className="w-full" disabled={submit.isPending}>{t.auth.sendLink}</Button>
        </form>
      )}
    </AuthCard>
  );
}

export function ResetPasswordForm() {
  const { t, href } = useI18n();
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const submit = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/auth/reset-password", { body: { token, new_password: password } }), t.auth.verifyFailed),
  });
  return (
    <AuthCard title={t.auth.resetTitle}>
      {!token ? (
        <FormMessage>{t.auth.invalidLink}</FormMessage>
      ) : submit.isSuccess ? (
        <>
          <FormMessage tone="success">{t.auth.resetDone}</FormMessage>
          <Link href={href("/login")} className={buttonVariants({ className: "w-full" })}>{t.nav.login}</Link>
        </>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            submit.mutate();
          }}
        >
          <Field label={t.auth.newPassword} htmlFor="reset-password" hint={t.auth.passwordHint}>
            <Input id="reset-password" type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <FormMessage>{errorText(submit.error, t)}</FormMessage>
          <Button type="submit" className="w-full" disabled={submit.isPending}>{t.auth.resetButton}</Button>
        </form>
      )}
    </AuthCard>
  );
}
