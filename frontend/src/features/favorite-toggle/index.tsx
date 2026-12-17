"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HeartIcon } from "lucide-react";

import { useSession } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";

export const FAVORITES_KEY = ["favorites"] as const;

/** Ids of the user's favorite gigs (the first 100 is plenty for the heart icon). */
function useFavoriteIds(enabled: boolean) {
  return useQuery({
    queryKey: [...FAVORITES_KEY, "ids"],
    enabled,
    queryFn: async () => {
      const page = unwrap(await api.GET("/api/v1/favorites", { params: { query: { limit: 100 } } }));
      return new Set(page.items.map((gig) => gig.id));
    },
  });
}

export function FavoriteButton({ gigId }: { gigId: number }) {
  const { t } = useI18n();
  const session = useSession();
  const queryClient = useQueryClient();
  const { data: ids } = useFavoriteIds(session.status === "authenticated");
  const active = ids?.has(gigId) ?? false;

  const toggle = useMutation({
    mutationFn: async () => {
      const path = { params: { path: { gig_id: gigId } } };
      unwrap(active ? await api.DELETE("/api/v1/favorites/{gig_id}", path) : await api.PUT("/api/v1/favorites/{gig_id}", path));
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: FAVORITES_KEY }),
  });

  if (session.status !== "authenticated") return null;
  const label = active ? t.gig.unfavorite : t.gig.favorite;
  return (
    <Button variant="outline" size="sm" aria-pressed={active} onClick={() => toggle.mutate()} disabled={toggle.isPending}>
      <HeartIcon className={cn(active && "fill-rose-500 text-rose-500")} aria-hidden />
      {label}
    </Button>
  );
}
