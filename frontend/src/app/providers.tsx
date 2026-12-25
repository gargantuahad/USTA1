"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";

import { bootstrapSession } from "@/entities/session";
import { watchErrors } from "@/shared/lib/report-error";
import { Toaster } from "@/shared/ui/toast";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, retry: (count, error) => count < 2 && !("status" in error && Number(error.status) < 500) },
        },
      }),
  );

  useEffect(() => {
    void bootstrapSession();
    return watchErrors();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <Toaster>{children}</Toaster>
    </QueryClientProvider>
  );
}
