"use client";

import { useQuery } from "@tanstack/react-query";

import { useSession } from "@/entities/session";
import { api } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { Skeleton } from "@/shared/ui/skeleton";
import { GigDetails } from "@/widgets/gig-details";

/** Unpublished gigs are hidden from the public API, but their seller and admins may preview
 * them. The server could not load the gig, so try again with the user's token. */
export function OwnerPreview({ gigId, notFound }: { gigId: number; notFound: React.ReactNode }) {
  const { t, lang } = useI18n();
  const session = useSession();
  const { data, isPending } = useQuery({
    queryKey: ["gig", gigId, "preview"],
    enabled: session.status === "authenticated",
    queryFn: async () => (await api.GET("/api/v1/gigs/{gig_id}", { params: { path: { gig_id: gigId } } })).data ?? null,
  });

  if (session.status === "loading" || (session.status === "authenticated" && isPending)) {
    return <Skeleton className="h-96 w-full" />;
  }
  if (!data) return <>{notFound}</>;
  return <GigDetails gig={data} reviews={[]} lang={lang} t={t} />;
}
