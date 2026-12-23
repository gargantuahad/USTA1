"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import type { UserRole } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { Skeleton } from "@/shared/ui/skeleton";

import { useSession } from "../model/session";

/** Client-side guard for signed-in pages. It only decides what to render: the API enforces
 * every permission itself. */
export function RequireAuth({ roles, children }: { roles?: UserRole[]; children: ReactNode }) {
  const session = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const { t, href } = useI18n();

  useEffect(() => {
    if (session.status === "anonymous") {
      // Keep the query string: the fake checkout page, for one, needs ?payment=.
      const next = `${pathname}${window.location.search}`;
      router.replace(`${href("/login")}?next=${encodeURIComponent(next)}`);
    }
  }, [session.status, router, href, pathname]);

  if (session.status !== "authenticated") {
    return (
      <div className="space-y-3" aria-busy="true" aria-label={t.common.loading}>
        <Skeleton className="h-8 w-1/3" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }
  if (roles && !roles.includes(session.user.role)) {
    return <p className="text-muted-foreground py-12 text-center">{t.common.forbidden}</p>;
  }
  return <>{children}</>;
}
