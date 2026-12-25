"use client";

import { RequireAuth } from "@/entities/session";
import { GigForm } from "@/features/gig-form";

export function NewGigPage() {
  return (
    <RequireAuth roles={["seller"]}>
      <GigForm />
    </RequireAuth>
  );
}
