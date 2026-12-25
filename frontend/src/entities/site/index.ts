"use client";

import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/shared/api";

/** Facts about this deployment (are emails on, are payments real). They change with a deploy. */
export function useSiteInfo() {
  return useQuery({
    queryKey: ["site"],
    staleTime: Infinity,
    queryFn: async () => unwrap(await api.GET("/api/v1/site")),
  });
}
