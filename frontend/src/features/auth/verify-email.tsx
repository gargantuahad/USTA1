"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { reloadUser, useSession } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";

import { AuthCard } from "./auth-card";

export function VerifyEmail() {
  const { t, href } = useI18n();
  const token = useSearchParams().get("token") ?? "";
  const session = useSession();
  const verify = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/auth/verify-email", { body: { token } }), t.auth.verifyFailed),
    onSuccess: () => {
      if (session.status === "authenticated") void reloadUser();
    },
  });
  const { mutate } = verify;

  useEffect(() => {
    if (token) mutate();
  }, [token, mutate]);

  return (
    <AuthCard title={t.auth.verifyTitle}>
      {!token ? (
        <FormMessage>{t.auth.invalidLink}</FormMessage>
      ) : verify.isSuccess ? (
        <>
          <FormMessage tone="success">{t.auth.verified}</FormMessage>
          <Link href={href(session.status === "authenticated" ? "/" : "/login")} className={buttonVariants({ className: "w-full" })}>
            {session.status === "authenticated" ? t.common.toHome : t.nav.login}
          </Link>
        </>
      ) : verify.isError ? (
        <FormMessage>{t.auth.verifyFailed}</FormMessage>
      ) : (
        <p role="status" className="text-muted-foreground text-sm">{t.auth.verifying}</p>
      )}
    </AuthCard>
  );
}
