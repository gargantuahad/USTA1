"use client";

import { useQuery } from "@tanstack/react-query";

import { GigGrid } from "@/entities/gig";
import { RequireAuth } from "@/entities/session";
import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { Skeleton } from "@/shared/ui/skeleton";

function FavoriteList() {
  const { t, lang } = useI18n();
  const favorites = useQuery({
    queryKey: ["favorites", "list"],
    queryFn: async () => unwrap(await api.GET("/api/v1/favorites", { params: { query: { limit: 100 } } })),
  });
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t.favorites.title}</h1>
      {favorites.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : favorites.data?.items.length ? (
        <GigGrid gigs={favorites.data.items} lang={lang} t={t} />
      ) : (
        <p className="text-muted-foreground py-12 text-center">{t.favorites.empty}</p>
      )}
    </div>
  );
}

export function FavoritesPage() {
  return (
    <RequireAuth>
      <FavoriteList />
    </RequireAuth>
  );
}
