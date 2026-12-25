"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { useSession } from "@/entities/session";
import { api, unwrap, type Gig } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { FormMessage } from "@/shared/ui/field";
import { ReasonAction } from "@/shared/ui/reason-action";

/** For admins, on a published gig: take it off the marketplace with a reason for the seller, who
 * can correct it and send it for review again. */
export function TakeDownGig({ gig }: { gig: Pick<Gig, "id" | "status"> }) {
  const { t } = useI18n();
  const session = useSession();
  const router = useRouter();
  const queryClient = useQueryClient();
  const takeDown = useMutation({
    mutationFn: async (reason: string) =>
      unwrap(
        await api.POST("/api/v1/admin/gigs/{gig_id}/reject", { params: { path: { gig_id: gig.id } }, body: { reason } }),
        t.common.error,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["gig", gig.id] });
      router.refresh();
    },
  });
  if (session.user?.role !== "admin" || (gig.status !== "active" && gig.status !== "paused")) return null;
  return (
    <div className="space-y-2">
      <ReasonAction label={t.admin.takeDown} reasonLabel={t.admin.rejectReason} disabled={takeDown.isPending} onConfirm={(reason) => takeDown.mutate(reason)} />
      <FormMessage>{errorText(takeDown.error, t)}</FormMessage>
    </div>
  );
}
