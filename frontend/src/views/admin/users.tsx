"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { ReasonAction } from "@/shared/ui/reason-action";
import { Skeleton } from "@/shared/ui/skeleton";

export function UsersTab() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const users = useQuery({
    queryKey: ["admin", "users", submitted],
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/admin/users", { params: { query: { query: submitted || undefined, limit: 50 } } })),
  });
  const change = useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason?: string }) => {
      const path = { params: { path: { user_id: id } } };
      return reason === undefined
        ? unwrap(await api.POST("/api/v1/admin/users/{user_id}/reactivate", path), t.common.error)
        : unwrap(await api.POST("/api/v1/admin/users/{user_id}/suspend", { ...path, body: { reason } }), t.common.error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin", "users"] }),
  });

  return (
    <div className="space-y-3">
      <form
        role="search"
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setSubmitted(query.trim());
        }}
      >
        <Input aria-label={t.admin.searchUsers} placeholder={t.admin.searchUsers} value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-sm" />
        <Button type="submit" variant="outline">{t.home.searchButton}</Button>
      </form>
      <FormMessage>{errorText(change.error, t)}</FormMessage>
      {users.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : (
        <ul className="divide-y rounded-xl border">
          {users.data?.items.map((user) => (
            <li key={user.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{user.profile?.full_name ?? "—"}</p>
                <p className="text-muted-foreground">{user.email}</p>
              </div>
              <Badge variant="outline">{t.admin.roles[user.role]}</Badge>
              <Badge variant={user.status === "active" ? "secondary" : "destructive"}>{t.admin.userStatus[user.status]}</Badge>
              {user.role === "admin" ? null : user.status === "suspended" ? (
                <Button size="sm" variant="outline" onClick={() => change.mutate({ id: user.id })} disabled={change.isPending}>
                  {t.admin.reactivate}
                </Button>
              ) : (
                <ReasonAction label={t.admin.suspend} reasonLabel={t.admin.suspendReason} disabled={change.isPending} onConfirm={(reason) => change.mutate({ id: user.id, reason })} />
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
