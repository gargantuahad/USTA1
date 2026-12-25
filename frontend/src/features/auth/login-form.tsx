"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { login, LoginError } from "@/entities/session";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { safeRedirect } from "@/shared/lib/safe-redirect";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { AuthCard } from "./auth-card";
import { ResendVerification } from "./resend-verification";

export function LoginForm() {
  const { t, href } = useI18n();
  const router = useRouter();
  const wanted = useSearchParams().get("next");
  const next = safeRedirect(wanted, href("/"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const submit = useMutation({
    mutationFn: () => login(email.trim(), password),
    onSuccess: () => router.replace(next),
  });
  const unverified = submit.error instanceof LoginError && submit.error.status === 403 && /verif/i.test(submit.error.message);

  return (
    <AuthCard
      title={t.auth.loginTitle}
      footer={
        <>
          {t.auth.noAccount} <Link href={`${href("/register")}${wanted ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-primary font-medium underline underline-offset-4">{t.nav.register}</Link>
        </>
      }
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          submit.mutate();
        }}
      >
        <Field label={t.auth.email} htmlFor="login-email">
          <Input id="login-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label={t.auth.password} htmlFor="login-password">
          <Input id="login-password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {unverified ? <FormMessage tone="info">{t.auth.unverified}</FormMessage> : <FormMessage>{errorText(submit.error, t)}</FormMessage>}
        <Button type="submit" className="w-full" disabled={submit.isPending}>{t.auth.loginButton}</Button>
      </form>
      {unverified ? <ResendVerification email={email.trim()} /> : null}
      <Link href={href("/forgot-password")} className="text-primary block text-center text-sm hover:underline">
        {t.auth.forgot}
      </Link>
    </AuthCard>
  );
}
