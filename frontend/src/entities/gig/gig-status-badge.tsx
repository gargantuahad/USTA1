import type { GigStatus } from "@/shared/api";
import type { Dictionary } from "@/shared/i18n";
import { Badge } from "@/shared/ui/badge";

const VARIANT: Record<GigStatus, "default" | "secondary" | "destructive" | "outline"> = {
  draft: "outline",
  pending_review: "secondary",
  active: "default",
  paused: "outline",
  rejected: "destructive",
  deleted: "outline",
};

export function GigStatusBadge({ status, t }: { status: GigStatus; t: Dictionary }) {
  return <Badge variant={VARIANT[status]}>{t.seller.gigStatus[status]}</Badge>;
}
