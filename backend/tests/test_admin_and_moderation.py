from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import ledger
from app.cli import check_books, create_admin
from app.core.config import settings
from app.domain.marketplace import EscrowStatus, Order
from app.domain.payments import Refund
from app.domain.user import User, UserRole
from tests.conftest import GIG_PAYLOAD, Market, auth_headers, place_order

API = settings.API_V1_STR


async def _status(client: AsyncClient, market: Market, gig_id: int, new: str, who: str = "seller") -> int:
    response = await client.patch(f"{API}/gigs/{gig_id}/status", json={"status": new}, headers=market.h[who])
    return response.status_code


async def test_gig_moderation_lifecycle(client: AsyncClient, market: Market) -> None:
    created = await client.post(
        f"{API}/gigs", json={**GIG_PAYLOAD, "category_id": market.category["id"]}, headers=market.h["seller"]
    )
    gig_id = created.json()["id"]
    assert created.json()["status"] == "draft"

    # Sellers cannot publish themselves, and drafts are invisible to everyone else.
    assert await _status(client, market, gig_id, "active") == 409
    assert (await client.get(f"{API}/gigs/{gig_id}")).status_code == 404
    assert (await client.get(f"{API}/gigs/{gig_id}", headers=market.h["buyer"])).status_code == 404
    assert (await client.get(f"{API}/gigs/{gig_id}", headers=market.h["seller"])).status_code == 200
    assert (await client.get(f"{API}/gigs/{gig_id}", headers=market.h["admin"])).status_code == 200

    assert await _status(client, market, gig_id, "pending_review") == 200
    queue = await client.get(f"{API}/admin/gigs/moderation", headers=market.h["admin"])
    assert [g["id"] for g in queue.json()["items"]] == [gig_id]
    assert (await client.get(f"{API}/admin/gigs/moderation", headers=market.h["seller"])).status_code == 403

    rejected = await client.post(
        f"{API}/admin/gigs/{gig_id}/reject", json={"reason": "Blurry images"}, headers=market.h["admin"]
    )
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["rejection_reason"] == "Blurry images"
    assert await _status(client, market, gig_id, "pending_review") == 200
    page = await client.get(f"{API}/gigs/{gig_id}", headers=market.h["seller"])
    assert page.json()["rejection_reason"] is None

    approved = await client.post(f"{API}/admin/gigs/{gig_id}/approve", headers=market.h["admin"])
    assert approved.json()["status"] == "active"
    assert (
        await client.post(f"{API}/admin/gigs/{gig_id}/approve", headers=market.h["admin"])
    ).status_code == 409

    # Pause and resume are the seller's call.
    assert await _status(client, market, gig_id, "paused") == 200
    assert (await client.get(f"{API}/gigs/{gig_id}")).status_code == 404
    assert await _status(client, market, gig_id, "active") == 200
    # Admins moderate through the admin endpoints, and strangers not at all.
    assert await _status(client, market, gig_id, "paused", who="admin") == 403
    assert await _status(client, market, gig_id, "paused", who="other") == 403

    # Changing what buyers see sends the gig back to review; changing the price does not.
    edited = await client.patch(
        f"{API}/gigs/{gig_id}", json={"delivery_time_days": 4}, headers=market.h["seller"]
    )
    assert edited.json()["status"] == "active"
    edited = await client.patch(
        f"{API}/gigs/{gig_id}", json={"title": "Totally different gig"}, headers=market.h["seller"]
    )
    assert edited.json()["status"] == "pending_review"

    mine = await client.get(f"{API}/gigs/mine", headers=market.h["seller"])
    assert mine.status_code == 200, mine.text
    assert {g["id"] for g in mine.json()["items"]} == {gig_id, market.gig["id"]}
    assert (await client.delete(f"{API}/gigs/{gig_id}", headers=market.h["seller"])).status_code == 204
    assert (await client.get(f"{API}/gigs/{gig_id}", headers=market.h["seller"])).status_code == 404


async def test_dispute_resolution(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    orders = [await place_order(client, market, "delivered") for _ in range(3)]
    disputes = []
    for order in orders:
        opened = await client.post(
            f"{API}/orders/{order['id']}/dispute", json={"reason": "Wrong colours"}, headers=market.h["buyer"]
        )
        assert opened.status_code == 200
    listed = await client.get(f"{API}/admin/disputes", headers=market.h["admin"])
    assert listed.json()["total"] == 3
    disputes = [d["id"] for d in listed.json()["items"]]
    assert (await client.get(f"{API}/admin/disputes", headers=market.h["buyer"])).status_code == 403

    def resolve(dispute_id: int, **body: object) -> object:
        return client.post(f"{API}/admin/disputes/{dispute_id}/resolve", json=body, headers=market.h["admin"])

    refund = await resolve(disputes[0], outcome="refund", resolution="Seller did not deliver")  # type: ignore[misc]
    assert refund.status_code == 200, refund.text
    assert refund.json()["order"]["status"] == "cancelled"
    assert refund.json()["order"]["escrow_status"] == "refunded"
    assert (await resolve(disputes[0], outcome="release", resolution="again")).status_code == 409  # type: ignore[misc]

    release = await resolve(disputes[1], outcome="release", resolution="Work matches the brief")  # type: ignore[misc]
    assert release.json()["order"]["status"] == "completed"
    assert release.json()["order"]["escrow_status"] == "released"

    bad = await resolve(disputes[2], outcome="partial", resolution="Half", refund_amount=1500000)  # type: ignore[misc]
    assert bad.status_code == 409
    partial = await resolve(disputes[2], outcome="partial", resolution="Half", refund_amount=500000)  # type: ignore[misc]
    assert partial.status_code == 200, partial.text
    order = partial.json()["order"]
    assert order["escrow_status"] == "partial_refund"
    assert (order["platform_fee"], order["seller_amount"]) == (100000, 900000)
    assert partial.json()["refund_amount"] == 500000

    refunds = (await db.execute(select(Refund.amount).order_by(Refund.id))).scalars().all()
    assert refunds == [1500000, 500000]
    # Both sides are told the outcome and the admin's explanation.
    for side in ("buyer", "seller"):
        notices = (await client.get(f"{API}/notifications", headers=market.h[side])).json()["items"]
        told = [n["params"]["reason"] for n in notices if n["type"] == "dispute_resolved"]
        assert sorted(told) == ["Half", "Seller did not deliver", "Work matches the brief"]
    # Seller earned 1,350,000 on the released order and 900,000 on the partial one.
    assert await ledger.balance(db, ledger.seller_payable(market.seller.id)) == -(1350000 + 900000)
    assert await ledger.balance(db, ledger.REVENUE) == -(150000 + 100000)
    assert (await ledger.reconcile(db)).ok
    open_left = await client.get(f"{API}/admin/disputes", headers=market.h["admin"])
    assert open_left.json()["total"] == 0


async def test_suspend_and_reactivate(client: AsyncClient, market: Market) -> None:
    found = await client.get(f"{API}/admin/users", params={"query": "dana"}, headers=market.h["admin"])
    assert [u["email"] for u in found.json()["items"]] == ["seller@example.com"]

    suspended = await client.post(
        f"{API}/admin/users/{market.seller.id}/suspend",
        json={"reason": "Fraud reports"},
        headers=market.h["admin"],
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"
    # The seller's existing access token stops working immediately, and the gig goes offline.
    assert (await client.get(f"{API}/auth/me", headers=market.h["seller"])).status_code == 403
    assert (await client.get(f"{API}/gigs/{market.gig['id']}")).status_code == 404
    login = await client.post(
        f"{API}/auth/login", data={"username": "seller@example.com", "password": "correct-horse-battery"}
    )
    assert login.status_code == 403

    cannot = await client.post(
        f"{API}/admin/users/{market.admin.id}/suspend", json={"reason": "x"}, headers=market.h["admin"]
    )
    assert cannot.status_code == 403
    assert (
        await client.post(
            f"{API}/admin/users/{market.buyer.id}/suspend", json={"reason": "x"}, headers=market.h["seller"]
        )
    ).status_code == 403

    back = await client.post(f"{API}/admin/users/{market.seller.id}/reactivate", headers=market.h["admin"])
    assert back.json()["status"] == "active"
    await auth_headers(client, "seller@example.com")


async def test_cli_creates_and_promotes_admins(db: AsyncSession) -> None:
    assert (
        await create_admin("Boss@Example.com", "Boss", "a-long-admin-password")
        == "Created admin Boss@Example.com"
    )
    boss = (await db.execute(select(User).where(User.email == "boss@example.com"))).scalar_one()
    assert boss.role == UserRole.ADMIN and boss.is_verified
    from tests.conftest import create_user

    await create_user(db, "helper@example.com")
    assert "Promoted" in await create_admin("helper@example.com", "Helper", "unused-password-123")


async def test_check_books_command(
    client: AsyncClient, market: Market, db: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    """The operator's check (also run by the restore drill) passes on healthy books and names the
    problem when they disagree with the orders."""
    await place_order(client, market)
    assert await check_books()
    assert "The books balance." in capsys.readouterr().out

    order = await db.scalar(select(Order).where(Order.escrow_status == EscrowStatus.HELD).limit(1))
    assert order is not None
    order.amount += 100  # an order that no longer matches what the ledger holds for it
    await db.commit()
    assert not await check_books()
    assert "PROBLEM: platform:escrow is" in capsys.readouterr().out


async def test_editing_approved_content_needs_a_new_review(client: AsyncClient, market: Market) -> None:
    gig, seller = market.gig, market.h["seller"]
    url = f"{API}/gigs/{gig['id']}"
    fields = ("type", "title", "description", "price", "delivery_time_days", "revisions", "features")
    packages = [{key: package[key] for key in fields} for package in gig["packages"]]
    same = {"title": gig["title"], "description": gig["description"], "tags": gig["tags"]}

    async def edit(**changes: object) -> dict[str, Any]:
        response = await client.patch(url, json={**same, **changes}, headers=seller)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    # Saving the form without changes, or with a new price, keeps the gig published.
    assert (await edit(packages=packages))["status"] == "active"
    packages[0]["price"] += 1000
    repriced = await edit(packages=packages)
    assert (repriced["status"], repriced["packages"][0]["price"]) == ("active", packages[0]["price"])
    assert repriced["packages"][0]["id"] == gig["packages"][0]["id"]  # orders keep their package

    # New package texts were a way around moderation.
    packages[0]["description"] = "Something the moderator never saw"
    assert (await edit(packages=packages))["status"] == "pending_review"
    await client.post(f"{API}/admin/gigs/{gig['id']}/approve", headers=market.h["admin"])
    package_url = f"{url}/packages/{gig['packages'][0]['id']}"
    await client.patch(package_url, json={"title": "Another sneaky text"}, headers=seller)
    assert (await client.get(url, headers=seller)).json()["status"] == "pending_review"


async def test_replacing_packages(client: AsyncClient, market: Market) -> None:
    await place_order(client, market, "active")
    url, seller = f"{API}/gigs/{market.gig['id']}", market.h["seller"]
    new = {"type": "premium", "title": "All", "description": "In", "price": 900000, "delivery_time_days": 9}
    changed = await client.patch(url, json={"packages": [new]}, headers=seller)
    active = {p["type"]: p["is_active"] for p in changed.json()["packages"]}
    assert active == {"basic": False, "premium": True}  # the ordered package is retired, not deleted
    twice = await client.patch(url, json={"packages": [new, new]}, headers=seller)
    assert twice.status_code == 400
    premium = next(p for p in changed.json()["packages"] if p["type"] == "premium")
    last = await client.delete(f"{url}/packages/{premium['id']}", headers=seller)
    assert last.status_code == 409
