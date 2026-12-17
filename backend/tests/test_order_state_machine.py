"""Every (starting state, action, actor) combination, checked against the rules in the roadmap.

The expected table here is written out independently of app/application/orders.py on purpose:
if someone edits the transition table, this test makes them say so twice.
"""

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import ledger
from app.core.config import settings
from app.domain.marketplace import Dispute, Order
from app.domain.payments import LedgerEntry, Refund
from app.utils.time import utcnow
from tests.conftest import Market, place_order, set_order_status

API = settings.API_V1_STR
STATUSES = ["pending_payment", "active", "delivered", "revision", "completed", "cancelled", "disputed"]

ACTIONS: dict[str, tuple[str, dict[str, Any]]] = {
    "deliver": ("deliver", {"delivery_message": "Done"}),
    "revision": ("revision", {"revision_message": "Please change"}),
    "approve": ("approve", {}),
    "cancel": ("cancel", {"reason": "Changed plans"}),
    "dispute": ("dispute", {"reason": "Not as described"}),
}

# (action, actor) -> {starting state: resulting state}. Anything missing must fail.
LEGAL: dict[tuple[str, str], dict[str, str]] = {
    ("deliver", "seller"): {"active": "delivered", "revision": "delivered"},
    ("revision", "buyer"): {"delivered": "revision"},
    ("approve", "buyer"): {"delivered": "completed"},
    ("cancel", "buyer"): {"pending_payment": "cancelled"},  # active only after the deadline, see below
    ("cancel", "seller"): {"pending_payment": "cancelled", "active": "cancelled"},
    ("dispute", "buyer"): {s: "disputed" for s in ("active", "delivered", "revision")},
    ("dispute", "seller"): {s: "disputed" for s in ("active", "delivered", "revision")},
}
# Actions an actor may never take, whatever the state (403 rather than 409).
NEVER = {("deliver", "buyer"), ("revision", "seller"), ("approve", "seller")}


async def test_transition_table(client: AsyncClient, market: Market) -> None:
    failures = []
    for start in STATUSES:
        for action, (path, body) in ACTIONS.items():
            for actor in ("buyer", "seller"):
                order = await place_order(client, market, start)
                response = await client.post(
                    f"{API}/orders/{order['id']}/{path}", json=body, headers=market.h[actor]
                )
                expected_state = LEGAL.get((action, actor), {}).get(start)
                if expected_state is not None:
                    ok = response.status_code == 200 and response.json()["status"] == expected_state
                    expected = f"200 -> {expected_state}"
                elif (action, actor) in NEVER:
                    ok, expected = response.status_code == 403, "403"
                else:
                    ok, expected = response.status_code == 409, "409"
                if not ok:
                    failures.append(
                        f"{actor} {action} from {start}: got {response.status_code}, want {expected}"
                    )
    assert not failures, "\n".join(failures)


async def test_strangers_and_admins_cannot_act_as_parties(client: AsyncClient, market: Market) -> None:
    order = await place_order(client, market, "delivered")
    for path, body in ACTIONS.values():
        response = await client.post(
            f"{API}/orders/{order['id']}/{path}", json=body, headers=market.h["other"]
        )
        assert response.status_code == 403, path
    for path in ("deliver", "revision", "approve", "dispute"):
        response = await client.post(
            f"{API}/orders/{order['id']}/{path}", json=ACTIONS[path][1], headers=market.h["admin"]
        )
        assert response.status_code == 403, path


async def test_buyer_can_cancel_a_late_order(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    order = await place_order(client, market, "active")
    early = await client.post(
        f"{API}/orders/{order['id']}/cancel", json={"reason": "Slow"}, headers=market.h["buyer"]
    )
    assert early.status_code == 409
    await set_order_status(order["id"], "active", delivery_deadline=utcnow() - timedelta(minutes=1))
    late = await client.post(
        f"{API}/orders/{order['id']}/cancel", json={"reason": "Late"}, headers=market.h["buyer"]
    )
    assert late.status_code == 200, late.text
    assert late.json()["escrow_status"] == "refunded"
    refunds = (await db.execute(select(Refund.amount))).scalars().all()
    assert refunds == [order["amount"]]


async def test_cancel_before_payment_records_no_refund(
    client: AsyncClient, market: Market, db: AsyncSession
) -> None:
    order = await place_order(client, market, None)
    response = await client.post(
        f"{API}/orders/{order['id']}/cancel", json={"reason": "Oops"}, headers=market.h["buyer"]
    )
    assert response.status_code == 200
    assert await db.scalar(select(func.count()).select_from(Refund)) == 0
    assert await db.scalar(select(func.count()).select_from(LedgerEntry)) == 0


async def test_revision_limit(client: AsyncClient, market: Market) -> None:
    order = await place_order(client, market, "delivered")  # the basic package allows 1 revision
    first = await client.post(
        f"{API}/orders/{order['id']}/revision", json=ACTIONS["revision"][1], headers=market.h["buyer"]
    )
    assert first.status_code == 200
    await client.post(
        f"{API}/orders/{order['id']}/deliver", json=ACTIONS["deliver"][1], headers=market.h["seller"]
    )
    second = await client.post(
        f"{API}/orders/{order['id']}/revision", json=ACTIONS["revision"][1], headers=market.h["buyer"]
    )
    assert second.status_code == 409
    assert "revisions" in second.json()["detail"]


async def test_patch_cannot_change_status(client: AsyncClient, market: Market) -> None:
    order = await place_order(client, market, "active")
    sneaky = await client.patch(
        f"{API}/orders/{order['id']}",
        json={"status": "completed", "requirements": "x"},
        headers=market.h["buyer"],
    )
    assert sneaky.status_code == 422
    seller_edit = await client.patch(
        f"{API}/orders/{order['id']}", json={"requirements": "x"}, headers=market.h["seller"]
    )
    assert seller_edit.status_code == 403
    edit = await client.patch(
        f"{API}/orders/{order['id']}", json={"requirements": "Blue, please"}, headers=market.h["buyer"]
    )
    assert edit.status_code == 200
    assert edit.json()["requirements"] == "Blue, please"
    assert edit.json()["status"] == "active"


@pytest.mark.parametrize("second", ["approve", "dispute"])
async def test_concurrent_actions_apply_once(
    client: AsyncClient, market: Market, db: AsyncSession, second: str
) -> None:
    """Two simultaneous requests from DELIVERED: exactly one wins, and money moves once."""
    order = await place_order(client, market, "delivered")
    first = client.post(f"{API}/orders/{order['id']}/approve", headers=market.h["buyer"])
    if second == "approve":
        other = client.post(f"{API}/orders/{order['id']}/approve", headers=market.h["buyer"])
    else:
        other = client.post(
            f"{API}/orders/{order['id']}/dispute", json={"reason": "No"}, headers=market.h["seller"]
        )
    results = await asyncio.gather(first, other)
    assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]

    final = await db.scalar(select(Order.status).where(Order.id == order["id"]))
    revenue = await ledger.balance(db, ledger.REVENUE)
    releases = 1 if revenue == -order["platform_fee"] else 0 if revenue == 0 else -1
    disputes = await db.scalar(select(func.count()).select_from(Dispute))
    if final == "completed":
        assert (releases, disputes) == (1, 0)
    else:
        assert (final, releases, disputes) == ("disputed", 0, 1)


async def test_idempotent_order_creation(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    body = {"gig_id": market.gig["id"], "package_id": market.package_id}
    headers = {**market.h["buyer"], "Idempotency-Key": "checkout-123456"}
    first = await client.post(f"{API}/orders", json=body, headers=headers)
    retry = await client.post(f"{API}/orders", json=body, headers=headers)
    assert (first.status_code, retry.status_code) == (201, 200)
    assert first.json()["id"] == retry.json()["id"]
    racing = await asyncio.gather(
        *(
            client.post(
                f"{API}/orders", json=body, headers={**market.h["buyer"], "Idempotency-Key": "race-key-0001"}
            )
            for _ in range(3)
        )
    )
    assert len({r.json()["id"] for r in racing}) == 1, [r.text for r in racing]
    fresh = await client.post(f"{API}/orders", json=body, headers=market.h["buyer"])
    assert fresh.status_code == 201
    assert await db.scalar(select(func.count()).select_from(Order)) == 3
