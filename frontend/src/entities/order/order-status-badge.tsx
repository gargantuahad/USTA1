import type { OrderStatus } from "@/shared/api";
import type { Dictionary } from "@/shared/i18n";
import { Badge } from "@/shared/ui/badge";

const VARIANT: Record<OrderStatus, "default" | "secondary" | "destructive" | "outline"> = {
  pending_payment: "outline",
  active: "default",
  delivered: "secondary",
  revision: "secondary",
  completed: "outline",
  cancelled: "outline",
  disputed: "destructive",
};

export function OrderStatusBadge({ status, t }: { status: OrderStatus; t: Dictionary }) {
  return <Badge variant={VARIANT[status]}>{t.orders.status[status]}</Badge>;
}
