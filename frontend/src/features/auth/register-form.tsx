"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { login } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { safeRedirect } from "@/shared/lib/safe-redirect";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { AuthCard } from "./auth-card";
import { ResendVerification } from "./resend-verification";

type Role = "buyer" | "seller";

export function RegisterForm() {
  const { t, href, lang } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const [role, setRole] = useState<Role>(params.get("role") === "seller" ? "seller" : "buyer");
  const next = safeRedirect(params.get("next"), href(role === "seller" ? "/seller/gigs" : "/"));
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });

  const submit = useMutation({
    mutationFn: async () => {
      const email = form.email.trim();
      const user = unwrap(await api.POST("/api/v1/auth/register", { body: { ...form, email, role, lang } }), t.common.error);
      // Without email confirmation the account works at once.
      if (user.status === "active") await login(email, form.password);
      return user;
    },
    onSuccess: (user) => {
      if (user.status === "active") router.replace(next);
    },
  });

  if (submit.isSuccess && submit.data.status !== "active") {
    return (
      <AuthCard title={t.auth.registerTitle}>
        <FormMessage tone="success">{fmt(t.auth.checkEmail, { email: submit.data.email })}</FormMessage>
        <ResendVerification email={submit.data.email} />
      </AuthCard>
    );
  }

  const set = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));

  return (
    <AuthCard
      title={t.auth.registerTitle}
      footer={
        <>
          {t.auth.haveAccount} <Link href={href("/login")} className="text-primary font-medium underline underline-offset-4">{t.nav.login}</Link>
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
        <fieldset className="space-y-1.5">
          <legend className="text-sm font-medium">{t.auth.role}</legend>
          <div className="grid grid-cols-2 gap-2">
            {(["buyer", "seller"] as const).map((value) => (
              <label
                key={value}
                className={cn(
                  "cursor-pointer rounded-lg border px-3 py-2 text-center text-sm has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
                  role === value ? "border-primary bg-primary/5 font-medium" : "text-muted-foreground",
                )}
              >
                <input type="radio" name="role" value={value} checked={role === value} onChange={() => setRole(value)} className="sr-only" />
                {value === "buyer" ? t.auth.roleBuyer : t.auth.roleSeller}
              </label>
            ))}
          </div>
        </fieldset>
        <Field label={t.auth.fullName} htmlFor="reg-name">
          <Input id="reg-name" autoComplete="name" required maxLength={255} value={form.full_name} onChange={set("full_name")} />
        </Field>
        <Field label={t.auth.email} htmlFor="reg-email">
          <Input id="reg-email" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
        </Field>
        <Field label={t.auth.password} htmlFor="reg-password" hint={t.auth.passwordHint}>
          <Input id="reg-password" type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={form.password} onChange={set("password")} aria-describedby="reg-password-hint" />
        </Field>
        <FormMessage>{errorText(submit.error, t)}</FormMessage>
        <Button type="submit" className="w-full" disabled={submit.isPending || submit.isSuccess}>{t.auth.registerButton}</Button>
      </form>
    </AuthCard>
  );
}
