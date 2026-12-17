"use client";

import { useQuery } from "@tanstack/react-query";
import { BellIcon } from "lucide-react";
import Link from "next/link";

import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { cn } from "@/shared/lib/utils";
import { buttonVariants } from "@/shared/ui/button";

export const UNREAD_QUERY_KEY = ["notifications", "unread"] as const;

export function NotificationBell() {
  const { t, href } = useI18n();
  const { data: unread = 0 } = useQuery({
    queryKey: UNREAD_QUERY_KEY,
    queryFn: async () =>
      unwrap(await api.GET("/api/v1/notifications", { params: { query: { limit: 1 } } })).unread_count,
    refetchInterval: 60_000,
  });
  const label = unread ? `${t.nav.notifications} (${unread})` : t.nav.notifications;

  return (
    <Link href={href("/notifications")} aria-label={label} title={label} className={cn(buttonVariants({ variant: "ghost", size: "icon" }), "relative")}>
      <BellIcon />
      {unread ? (
        <span className="bg-primary text-primary-foreground absolute -top-0.5 -right-0.5 min-w-4 rounded-full px-1 text-[10px] leading-4">
          {unread > 99 ? "99+" : unread}
        </span>
      ) : null}
    </Link>
  );
}
