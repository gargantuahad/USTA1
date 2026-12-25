"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { adoptToken, reloadUser, RequireAuth, useSession } from "@/entities/session";
import { useSiteInfo } from "@/entities/site";
import { api, unwrap, type User } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Textarea } from "@/shared/ui/textarea";

function ProfileForm({ user }: { user: User }) {
  const { t } = useI18n();
  const site = useSiteInfo();
  const [form, setForm] = useState({
    full_name: user.profile?.full_name ?? "",
    bio: user.profile?.bio ?? "",
    city: user.profile?.city ?? "",
  });
  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PATCH("/api/v1/users/me/profile", {
          body: { full_name: form.full_name.trim(), bio: form.bio.trim() || null, city: form.city.trim() || null },
        }),
        t.common.error,
      ),
    onSuccess: () => reloadUser(),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h1 className="text-xl font-semibold">{t.account.title}</h1>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <p className="flex items-center gap-2 text-sm">
            {user.email}
            {user.is_verified || site.data?.email_verification ? (
              <Badge variant={user.is_verified ? "secondary" : "destructive"}>
                {user.is_verified ? t.account.verified : t.account.notVerified}
              </Badge>
            ) : null}
          </p>
          <Field label={t.account.fullName} htmlFor="profile-name">
            <Input id="profile-name" required maxLength={255} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </Field>
          <Field label={t.account.city} htmlFor="profile-city">
            <Input id="profile-city" maxLength={100} value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} />
          </Field>
          <Field label={t.account.bio} htmlFor="profile-bio">
            <Textarea id="profile-bio" maxLength={2000} value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} />
          </Field>
          {save.isSuccess ? <FormMessage tone="success">{t.account.saved}</FormMessage> : null}
          <FormMessage>{errorText(save.error, t)}</FormMessage>
          <Button type="submit" disabled={save.isPending}>{t.common.save}</Button>
        </form>
      </CardContent>
    </Card>
  );
}

function PasswordForm() {
  const { t } = useI18n();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/auth/change-password", { body: { current_password: current, new_password: next } }), t.common.error),
    // Changing the password signs out other sessions; this one continues with the new token.
    onSuccess: async (token) => {
      await adoptToken(token);
      setCurrent("");
      setNext("");
    },
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">{t.account.changePassword}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            change.mutate();
          }}
        >
          <Field label={t.account.currentPassword} htmlFor="pw-current">
            <Input id="pw-current" type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
          <Field label={t.account.newPassword} htmlFor="pw-new" hint={t.auth.passwordHint}>
            <Input id="pw-new" type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
          </Field>
          {change.isSuccess ? <FormMessage tone="success">{t.account.passwordChanged}</FormMessage> : null}
          <FormMessage>{errorText(change.error, t)}</FormMessage>
          <Button type="submit" disabled={change.isPending}>{t.common.save}</Button>
        </form>
      </CardContent>
    </Card>
  );
}

function Account() {
  const session = useSession();
  if (!session.user) return null;
  return (
    <div className="mx-auto grid max-w-xl gap-6">
      <ProfileForm user={session.user} />
      <PasswordForm />
    </div>
  );
}

export function AccountPage() {
  return (
    <RequireAuth>
      <Account />
    </RequireAuth>
  );
}
