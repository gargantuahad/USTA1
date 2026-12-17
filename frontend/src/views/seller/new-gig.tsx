"use client";

import { RequireAuth } from "@/entities/session";
import { CreateGigForm } from "@/features/create-gig";

export function NewGigPage() {
  return (
    <RequireAuth roles={["seller"]}>
      <CreateGigForm />
    </RequireAuth>
  );
}
