import { describe, expect, it } from "vitest";

import type { Order } from "@/shared/api";

import { availableActions } from "./index";

const order = (overrides: Partial<Order>) =>
  ({ status: "active", revision_count: 0, max_revisions: 1, delivery_deadline: "2099-01-01T00:00:00Z", ...overrides }) as Order;

describe("availableActions", () => {
  it("lets the buyer pay or cancel an unpaid order", () => {
    expect(availableActions(order({ status: "pending_payment" }), "buyer")).toEqual(["pay", "cancel"]);
  });
  it("lets the seller deliver, cancel or dispute active work", () => {
    expect(availableActions(order({ status: "active" }), "seller")).toEqual(["deliver", "cancel", "dispute"]);
  });
  it("lets the buyer cancel active work only after the deadline", () => {
    expect(availableActions(order({ status: "active" }), "buyer")).toEqual(["dispute"]);
    const late = order({ status: "active", delivery_deadline: "2020-01-01T00:00:00Z" });
    expect(availableActions(late, "buyer")).toEqual(["cancel", "dispute"]);
  });
  it("offers revisions until they run out", () => {
    expect(availableActions(order({ status: "delivered" }), "buyer")).toEqual(["approve", "revision", "dispute"]);
    expect(availableActions(order({ status: "delivered", revision_count: 1 }), "buyer")).toEqual(["approve", "dispute"]);
  });
  it.each(["completed", "cancelled", "disputed"] as const)("offers nothing once %s", (status) => {
    expect(availableActions(order({ status }), "buyer")).toEqual([]);
    expect(availableActions(order({ status }), "seller")).toEqual([]);
  });
});
