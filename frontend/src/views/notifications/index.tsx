"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";

import { RequireAuth } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { formatDate } from "@/shared/lib/dates";
import { safeRedirect } from "@/shared/lib/safe-redirect";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Skeleton } from "@/shared/ui/skeleton";

import { notificationText } from "./text";

const KEY = ["notifications", "list"];

function NotificationList() {
  const { t, lang, href } = useI18n();
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/v1/notifications", { params: { query: { limit: 50 } } })),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const readAll = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/v1/notifications/read-all")),
    onSuccess: refresh,
  });
  const readOne = useMutation({
    mutationFn: async (id: number) =>
      unwrap(await api.POST("/api/v1/notifications/{notification_id}/read", { params: { path: { notification_id: id } } })),
    onSuccess: refresh,
  });

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">{t.notifications.title}</h1>
        {list.data?.unread_count ? (
          <Button variant="outline" size="sm" onClick={() => readAll.mutate()} disabled={readAll.isPending}>
            {t.notifications.markAll}
          </Button>
        ) : null}
      </div>
      {list.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : list.data?.items.length ? (
        <ul className="divide-y rounded-xl border">
          {list.data.items.map((item) => {
            // action_url is a site path from the API ("/orders/5"); show it in the current language.
            const target = item.action_url ? safeRedirect(item.action_url, "") : "";
            const { title, text } = notificationText(item, t, lang);
            return (
              <li key={item.id} className={cn("flex gap-3 p-3", !item.is_read && "bg-primary/5")}>
                <span aria-hidden className={cn("mt-2 size-2 shrink-0 rounded-full", item.is_read ? "bg-transparent" : "bg-primary")} />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{title}</p>
                  <p className="text-muted-foreground text-sm">{text}</p>
                  <p className="text-muted-foreground mt-1 text-xs">{formatDate(item.created_at, lang, true)}</p>
                </div>
                {target ? (
                  <Link
                    href={href(target)}
                    onClick={() => !item.is_read && readOne.mutate(item.id)}
                    className="text-primary self-center text-sm hover:underline"
                  >
                    {t.notifications.open}
                  </Link>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-muted-foreground py-12 text-center">{t.notifications.empty}</p>
      )}
    </div>
  );
}

export function NotificationsPage() {
  return (
    <RequireAuth>
      <NotificationList />
    </RequireAuth>
  );
}
