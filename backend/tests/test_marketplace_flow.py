"""End-to-end walkthrough of the marketplace API.

It touches every router, so a relationship that is used without being loaded
(lazy="raise") fails here instead of in production.
"""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.marketplace import Notification, Order, OrderStatus
from app.domain.user import UserRole
from tests.conftest import auth_headers, create_user

API = settings.API_V1_STR

GIG = {
    "title": "Logo design for your small business",
    "description": "A clean, modern logo with three concepts and full source files. " * 2,
    "short_description": "Modern logos",
    "delivery_time_days": 5,
    "tags": ["logo", "branding"],
    "requirements": "Your company name and colours",
    "faq": [{"question": "Do I get source files?", "answer": "Yes, AI and SVG."}],
    "images": ["https://cdn.example.com/a.png", "https://cdn.example.com/b.png"],
    "packages": [
        {
            "type": "basic",
            "title": "Basic",
            "description": "One concept",
            "price": 1500000,
            "delivery_time_days": 3,
            "revisions": 1,
        },
        {
            "type": "premium",
            "title": "Premium",
            "description": "Three concepts",
            "price": 4500000,
            "delivery_time_days": 7,
            "revisions": 3,
        },
    ],
}


async def _setup(client: AsyncClient, db: AsyncSession) -> dict[str, Any]:
    admin = await create_user(db, "admin@example.com", role=UserRole.ADMIN)
    seller = await create_user(db, "seller@example.com", role=UserRole.SELLER, full_name="Dana")
    buyer = await create_user(db, "buyer@example.com", full_name="Arman")
    h = {
        "admin": await auth_headers(client, "admin@example.com"),
        "seller": await auth_headers(client, "seller@example.com"),
        "buyer": await auth_headers(client, "buyer@example.com"),
    }

    category = await client.post(
        f"{API}/categories", json={"name": "Design", "slug": "design"}, headers=h["admin"]
    )
    assert category.status_code == 201, category.text
    gig = await client.post(
        f"{API}/gigs",
        json={**GIG, "category_id": category.json()["id"]},
        headers=h["seller"],
    )
    assert gig.status_code == 201, gig.text
    activated = await client.patch(
        f"{API}/gigs/{gig.json()['id']}/status", json={"status": "active"}, headers=h["seller"]
    )
    assert activated.status_code == 200, activated.text
    return {
        "admin": admin,
        "seller": seller,
        "buyer": buyer,
        "h": h,
        "category": category.json(),
        "gig": activated.json(),
    }


async def test_categories(client: AsyncClient, db: AsyncSession) -> None:
    s = await _setup(client, db)
    cat_id = s["category"]["id"]
    child = await client.post(
        f"{API}/categories",
        json={"name": "Logos", "slug": "logos", "parent_id": cat_id},
        headers=s["h"]["admin"],
    )
    assert child.status_code == 201
    detail = await client.get(f"{API}/categories/{cat_id}")
    assert [c["slug"] for c in detail.json()["children"]] == ["logos"]
    roots = await client.get(f"{API}/categories")
    assert [c["slug"] for c in roots.json()] == ["design"]

    duplicate = await client.post(
        f"{API}/categories", json={"name": "D", "slug": "design"}, headers=s["h"]["admin"]
    )
    assert duplicate.status_code == 409
    forbidden = await client.post(
        f"{API}/categories", json={"name": "X", "slug": "x"}, headers=s["h"]["seller"]
    )
    assert forbidden.status_code == 403
    in_use = await client.delete(f"{API}/categories/{cat_id}", headers=s["h"]["admin"])
    assert in_use.status_code == 409


async def test_gig_page_search_and_public_profile(client: AsyncClient, db: AsyncSession) -> None:
    s = await _setup(client, db)
    gig = s["gig"]
    assert [p["type"] for p in gig["packages"]] == ["basic", "premium"]
    assert [i["url"] for i in gig["images"]] == GIG["images"]
    assert gig["seller"] == {
        "id": s["seller"].id,
        "role": "seller",
        "full_name": "Dana",
        "avatar_url": None,
        "seller_level": 0,
    }

    page = await client.get(f"{API}/gigs/{gig['id']}")
    assert page.status_code == 200, page.text
    assert page.json()["faq"][0]["question"] == "Do I get source files?"
    assert page.json()["views_count"] == 1
    again = await client.get(f"{API}/gigs/{gig['id']}")
    assert again.json()["views_count"] == 2

    searches: list[dict[str, Any]] = [
        {"query": "logo"},
        {"tags": ["branding"]},
        {"min_price": 4000000},
        {"sort_by": "price_asc"},
        {"sort_by": "price_desc", "seller_level": 0},
    ]
    for params in searches:
        found = await client.get(f"{API}/gigs", params=params)
        assert found.status_code == 200, (params, found.text)
        assert found.json()["total"] == 1, params
        item = found.json()["items"][0]
        assert item["min_price"] == 1500000
        assert item["main_image"] == GIG["images"][0]
    assert (await client.get(f"{API}/gigs", params={"max_price": 1000})).json()["total"] == 0
    assert (await client.get(f"{API}/gigs", params={"limit": 1000})).status_code == 422

    public = await client.get(f"{API}/users/{s['seller'].id}")
    assert public.status_code == 200
    assert "email" not in public.json()
    gigs = await client.get(f"{API}/users/{s['seller'].id}/gigs")
    assert gigs.json()["total"] == 1

    other_seller = await create_user(db, "other@example.com", role=UserRole.SELLER)
    _ = other_seller
    other = await auth_headers(client, "other@example.com")
    stolen = await client.patch(f"{API}/gigs/{gig['id']}", json={"title": "Mine now!"}, headers=other)
    assert stolen.status_code == 403

    edited = await client.patch(
        f"{API}/gigs/{gig['id']}",
        json={"title": "Logo design, fast", "images": ["https://cdn.example.com/c.png"]},
        headers=s["h"]["seller"],
    )
    assert edited.status_code == 200, edited.text
    assert [i["url"] for i in edited.json()["images"]] == ["https://cdn.example.com/c.png"]

    package = await client.post(
        f"{API}/gigs/{gig['id']}/packages",
        json={
            "type": "standard",
            "title": "Standard",
            "description": "Two concepts",
            "price": 3000000,
            "delivery_time_days": 5,
        },
        headers=s["h"]["seller"],
    )
    assert package.status_code == 201, package.text
    removed = await client.delete(
        f"{API}/gigs/{gig['id']}/packages/{package.json()['id']}", headers=s["h"]["seller"]
    )
    assert removed.status_code == 204


async def test_order_lifecycle_review_and_messages(client: AsyncClient, db: AsyncSession) -> None:
    s = await _setup(client, db)
    h = s["h"]
    gig = s["gig"]
    basic = gig["packages"][0]

    created = await client.post(
        f"{API}/orders",
        json={"gig_id": gig["id"], "package_id": basic["id"], "requirements": "Name: Usta"},
        headers=h["buyer"],
    )
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["status"] == "pending"
    assert order["platform_fee"] == 150000
    assert order["seller_amount"] == 1350000
    assert order["seller"]["full_name"] == "Dana"
    assert "email" not in order["buyer"]

    own = await client.post(
        f"{API}/orders", json={"gig_id": gig["id"], "package_id": basic["id"]}, headers=h["seller"]
    )
    assert own.status_code == 400

    for who, total in (("buyer", 1), ("seller", 1)):
        listed = await client.get(f"{API}/orders", headers=h[who])
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == total
    assert (await client.get(f"{API}/orders", headers=h["admin"])).json()["total"] == 1
    stranger = await create_user(db, "stranger@example.com")
    _ = stranger
    sh = await auth_headers(client, "stranger@example.com")
    assert (await client.get(f"{API}/orders/{order['id']}", headers=sh)).status_code == 403

    # Payment confirmation arrives in Phase 3; activate the order directly.
    await db.execute(update(Order).where(Order.id == order["id"]).values(status=OrderStatus.ACTIVE))
    await db.commit()

    delivered = await client.post(
        f"{API}/orders/{order['id']}/deliver",
        json={"delivery_message": "Here are your logos"},
        headers=h["seller"],
    )
    assert delivered.status_code == 200, delivered.text
    revision = await client.post(
        f"{API}/orders/{order['id']}/revision",
        json={"revision_message": "Bigger please"},
        headers=h["buyer"],
    )
    assert revision.json()["status"] == "revision"
    await client.post(
        f"{API}/orders/{order['id']}/deliver",
        json={"delivery_message": "Bigger now"},
        headers=h["seller"],
    )
    assert (await client.post(f"{API}/orders/{order['id']}/approve", headers=h["seller"])).status_code == 403
    approved = await client.post(f"{API}/orders/{order['id']}/approve", headers=h["buyer"])
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "completed"
    assert approved.json()["escrow_status"] == "released"

    review = await client.post(
        f"{API}/reviews",
        json={"order_id": order["id"], "rating": 4, "comment": "Great work"},
        headers=h["buyer"],
    )
    assert review.status_code == 201, review.text
    # The new review counts in the cached rating (it used to be left out).
    stats = await client.get(f"{API}/reviews/stats/gig/{gig['id']}")
    assert stats.json()["average_rating"] == 4.0
    assert stats.json()["total_reviews"] == 1
    assert stats.json()["rating_distribution"]["4"] == 1
    seller_stats = await client.get(f"{API}/reviews/stats/seller/{s['seller'].id}")
    assert seller_stats.json()["total_reviews"] == 1

    again = await client.post(
        f"{API}/reviews", json={"order_id": order["id"], "rating": 5}, headers=h["buyer"]
    )
    assert again.status_code == 400
    updated = await client.patch(
        f"{API}/reviews/{review.json()['id']}", json={"rating": 5}, headers=h["buyer"]
    )
    assert updated.status_code == 200, updated.text
    stats = await client.get(f"{API}/reviews/stats/gig/{gig['id']}")
    assert stats.json()["average_rating"] == 5.0

    reply = await client.post(
        f"{API}/reviews/{review.json()['id']}/response",
        json={"response": "Thank you!"},
        headers=h["seller"],
    )
    assert reply.status_code == 200, reply.text
    for url in (f"{API}/reviews/gig/{gig['id']}", f"{API}/users/{s['seller'].id}/reviews"):
        listed = await client.get(url)
        assert listed.status_code == 200, listed.text
        assert listed.json()["items"][0]["reviewer_name"] == "Arman"
        assert listed.json()["items"][0]["seller_response"] == "Thank you!"

    sent = await client.post(
        f"{API}/messages",
        json={"order_id": order["id"], "receiver_id": s["seller"].id, "content": "Thanks!"},
        headers=h["buyer"],
    )
    assert sent.status_code == 201, sent.text
    inbox = await client.get(f"{API}/messages", headers=h["seller"])
    assert inbox.status_code == 200, inbox.text
    # To the seller: the revision request and "Thanks!" (the two deliveries went to the buyer).
    assert inbox.json()["unread_count"] == 2
    thread = await client.get(f"{API}/messages/order/{order['id']}", headers=h["seller"])
    assert len(thread.json()) == 4
    read = await client.post(f"{API}/messages/order/{order['id']}/read-all", headers=h["seller"])
    assert read.json()["marked_read"] == 2

    notifications = (await db.execute(select(Notification.type))).scalars().all()
    assert "new_review" in notifications
    assert "new_message" in notifications


async def test_cancel_and_dispute(client: AsyncClient, db: AsyncSession) -> None:
    s = await _setup(client, db)
    h = s["h"]
    package_id = s["gig"]["packages"][0]["id"]
    orders = []
    for _ in range(2):
        created = await client.post(
            f"{API}/orders",
            json={"gig_id": s["gig"]["id"], "package_id": package_id},
            headers=h["buyer"],
        )
        orders.append(created.json())

    cancelled = await client.post(
        f"{API}/orders/{orders[0]['id']}/cancel", json={"reason": "Changed my mind"}, headers=h["buyer"]
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["escrow_status"] == "refunded"

    disputed = await client.post(
        f"{API}/orders/{orders[1]['id']}/dispute", json={"reason": "No response"}, headers=h["buyer"]
    )
    assert disputed.status_code == 200, disputed.text
    assert disputed.json()["status"] == "disputed"
    duplicate = await client.post(
        f"{API}/orders/{orders[1]['id']}/dispute", json={"reason": "Again"}, headers=h["buyer"]
    )
    assert duplicate.status_code == 400

    alert = (await db.execute(select(Notification).where(Notification.type == "dispute_opened"))).scalar_one()
    assert alert.user_id == s["admin"].id
    assert alert.related_entity_id is not None
