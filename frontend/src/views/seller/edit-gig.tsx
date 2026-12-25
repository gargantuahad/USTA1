"use client";

import { useQuery } from "@tanstack/react-query";

import { RequireAuth, useSession } from "@/entities/session";
import { GigForm } from "@/features/gig-form";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";

function EditGig({ gigId }: { gigId: number }) {
  const { t } = useI18n();
  const session = useSession();
  const gig = useQuery({
    queryKey: ["gig", gigId, "edit"],
    // The form starts from this once. A refetch would not change it, and must not: people type.
    staleTime: Infinity,
    gcTime: 0,
    queryFn: async () => unwrap(await api.GET("/api/v1/gigs/{gig_id}", { params: { path: { gig_id: gigId } } }), t.common.error),
  });
  if (gig.isPending) return <Skeleton className="h-96 w-full" />;
  if (gig.isError) return <FormMessage>{errorText(gig.error, t)}</FormMessage>;
  if (gig.data.seller_id !== session.user?.id) return <FormMessage>{t.common.forbidden}</FormMessage>;
  return <GigForm gig={gig.data} />;
}

export function EditGigPage({ rawId }: { rawId: string }) {
  const { t } = useI18n();
  const id = Number(rawId);
  return (
    <RequireAuth roles={["seller"]}>
      {Number.isInteger(id) && id > 0 ? <EditGig gigId={id} /> : <FormMessage>{t.common.notFound}</FormMessage>}
    </RequireAuth>
  );
}
