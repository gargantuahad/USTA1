"""Authorization matrix: every API route x {anonymous, buyer, seller, other user, admin}.

`PUBLIC` lists routes anyone may call. `DENIED` lists, for every other route, which callers must
be turned away and with which status code. A new route fails `test_every_route_is_classified`
until someone decides who may call it.

Here "seller" owns the gig and sells the order, "buyer" bought it, and "other" is an unrelated
seller. Denied requests must not change anything, so they all share one set of objects.
"""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.marketplace import Notification
from main import app
from tests.conftest import GIG_PAYLOAD, Market, payment_id, place_order

API = settings.API_V1_STR

PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("POST", "/auth/register"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
    ("POST", "/auth/verify-email"),
    ("POST", "/auth/resend-verification"),
    ("POST", "/auth/forgot-password"),
    ("POST", "/auth/reset-password"),
    ("GET", "/site"),
    ("POST", "/client-errors"),
    ("GET", "/categories"),
    ("GET", "/categories/{category_id}"),
    ("GET", "/gigs"),
    ("GET", "/gigs/{gig_id}"),
    ("GET", "/users/{user_id}"),
    ("GET", "/users/{user_id}/gigs"),
    ("GET", "/users/{user_id}/reviews"),
    ("GET", "/reviews/gig/{gig_id}"),
    ("GET", "/reviews/seller/{seller_id}"),
    ("GET", "/reviews/stats/gig/{gig_id}"),
    ("GET", "/reviews/stats/seller/{seller_id}"),
    # Authenticated by the provider's signature instead of a user token (see test_payments.py).
    ("POST", "/payments/webhooks/{provider_name}"),
}

ANY_USER: dict[str, int] = {"anon": 401}
ADMIN_ONLY = {"anon": 401, "buyer": 403, "seller": 403, "other": 403}
GIG_OWNER_OR_ADMIN = {"anon": 401, "buyer": 403, "other": 403}
ORDER_PARTIES = {"anon": 401, "other": 403}

DENIED: dict[tuple[str, str], dict[str, int]] = {
    # Account
    ("GET", "/auth/me"): ANY_USER,
    ("POST", "/auth/change-password"): ANY_USER,
    ("GET", "/users/me/profile"): ANY_USER,
    ("PATCH", "/users/me/profile"): ANY_USER,
    ("POST", "/media/images"): ANY_USER,
    ("GET", "/notifications"): ANY_USER,
    ("POST", "/notifications/read-all"): ANY_USER,
    # The notification belongs to the seller; others get 404 so its existence is not revealed.
    ("POST", "/notifications/{notification_id}/read"): {
        "anon": 401,
        "buyer": 404,
        "other": 404,
        "admin": 404,
    },
    ("GET", "/favorites"): ANY_USER,
    ("PUT", "/favorites/{gig_id}"): ANY_USER,
    ("DELETE", "/favorites/{gig_id}"): ANY_USER,
    # Catalogue
    ("POST", "/categories"): ADMIN_ONLY,
    ("PATCH", "/categories/{category_id}"): ADMIN_ONLY,
    ("DELETE", "/categories/{category_id}"): ADMIN_ONLY,
    ("POST", "/gigs"): {"anon": 401, "buyer": 403, "admin": 403},
    ("GET", "/gigs/mine"): {"anon": 401, "buyer": 403, "admin": 403},
    ("PATCH", "/gigs/{gig_id}"): GIG_OWNER_OR_ADMIN,
    ("DELETE", "/gigs/{gig_id}"): GIG_OWNER_OR_ADMIN,
    ("PATCH", "/gigs/{gig_id}/status"): {"anon": 401, "buyer": 403, "other": 403, "admin": 403},
    ("POST", "/gigs/{gig_id}/packages"): GIG_OWNER_OR_ADMIN,
    ("PATCH", "/gigs/{gig_id}/packages/{package_id}"): GIG_OWNER_OR_ADMIN,
    ("DELETE", "/gigs/{gig_id}/packages/{package_id}"): GIG_OWNER_OR_ADMIN,
    # Orders
    ("GET", "/orders"): ANY_USER,
    ("POST", "/orders"): ANY_USER,
    ("GET", "/orders/{order_id}"): ORDER_PARTIES,
    ("PATCH", "/orders/{order_id}"): {"anon": 401, "seller": 403, "other": 403, "admin": 403},
    ("POST", "/orders/{order_id}/deliver"): {"anon": 401, "buyer": 403, "other": 403, "admin": 403},
    ("POST", "/orders/{order_id}/approve"): {"anon": 401, "seller": 403, "other": 403, "admin": 403},
    ("POST", "/orders/{order_id}/revision"): {"anon": 401, "seller": 403, "other": 403, "admin": 403},
    ("POST", "/orders/{order_id}/cancel"): ORDER_PARTIES,
    ("POST", "/orders/{order_id}/dispute"): {"anon": 401, "other": 403, "admin": 403},
    ("POST", "/orders/{order_id}/checkout"): {"anon": 401, "seller": 403, "other": 403, "admin": 403},
    # The fake provider's pay button: only the buyer of the payment's order (404 for others).
    ("POST", "/payments/fake/{provider_payment_id}"): {
        "anon": 401,
        "seller": 404,
        "other": 404,
        "admin": 404,
    },
    ("GET", "/payments/balance"): {"anon": 401, "buyer": 403, "admin": 403},
    ("GET", "/payments/payouts"): {"anon": 401, "buyer": 403, "admin": 403},
    # Messages
    ("GET", "/messages"): ANY_USER,
    ("POST", "/messages"): ORDER_PARTIES,
    ("GET", "/messages/order/{order_id}"): ORDER_PARTIES,
    ("POST", "/messages/order/{order_id}/read-all"): ORDER_PARTIES,
    # The message was sent by the buyer; only the seller (its receiver) marks it read.
    ("PATCH", "/messages/{message_id}/read"): {"anon": 401, "buyer": 403, "other": 403},
    # Reviews
    ("POST", "/reviews"): {"anon": 401, "seller": 403, "other": 403, "admin": 403},
    ("PATCH", "/reviews/{review_id}"): {"anon": 401, "seller": 403, "other": 403, "admin": 403},
    ("POST", "/reviews/{review_id}/response"): {"anon": 401, "buyer": 403, "other": 403, "admin": 403},
    # Reports: the target must be visible to the reporter (see test_operations.py).
    ("POST", "/reports"): {"anon": 401},
    # Admin
    ("GET", "/admin/overview"): ADMIN_ONLY,
    ("GET", "/admin/reports"): ADMIN_ONLY,
    ("POST", "/admin/reports/{report_id}/resolve"): ADMIN_ONLY,
    ("GET", "/admin/audit"): ADMIN_ONLY,
    ("GET", "/admin/errors"): ADMIN_ONLY,
    ("DELETE", "/admin/errors/{error_id}"): ADMIN_ONLY,
    ("GET", "/admin/categories"): ADMIN_ONLY,
    ("GET", "/admin/gigs/moderation"): ADMIN_ONLY,
    ("POST", "/admin/gigs/{gig_id}/approve"): ADMIN_ONLY,
    ("POST", "/admin/gigs/{gig_id}/reject"): ADMIN_ONLY,
    ("GET", "/admin/disputes"): ADMIN_ONLY,
    ("GET", "/admin/disputes/{dispute_id}"): ADMIN_ONLY,
    ("POST", "/admin/disputes/{dispute_id}/resolve"): ADMIN_ONLY,
    ("GET", "/admin/users"): ADMIN_ONLY,
    ("GET", "/admin/users/{user_id}"): ADMIN_ONLY,
    ("POST", "/admin/users/{user_id}/suspend"): ADMIN_ONLY,
    ("POST", "/admin/users/{user_id}/reactivate"): ADMIN_ONLY,
    ("GET", "/admin/finance/reconcile"): ADMIN_ONLY,
    ("GET", "/admin/finance/refunds"): ADMIN_ONLY,
    ("POST", "/admin/finance/refunds/{refund_id}/retry"): ADMIN_ONLY,
}


def _routes() -> set[tuple[str, str]]:
    routes = set()
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            routes.add((method.upper(), path.removeprefix(API)))
    return routes


def test_every_route_is_classified() -> None:
    routes = _routes()
    unclassified = routes - PUBLIC - DENIED.keys()
    assert not unclassified, f"Add these routes to PUBLIC or DENIED: {sorted(unclassified)}"
    stale = (PUBLIC | DENIED.keys()) - routes
    assert not stale, f"These routes no longer exist: {sorted(stale)}"


async def test_denied_callers_are_turned_away(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    h = market.h
    live = await place_order(client, market, "delivered")
    done = await place_order(client, market, "delivered")
    approved = await client.post(f"{API}/orders/{done['id']}/approve", headers=h["buyer"])
    assert approved.status_code == 200
    review = await client.post(
        f"{API}/reviews", json={"order_id": done["id"], "rating": 5}, headers=h["buyer"]
    )
    assert review.status_code == 201, review.text
    message = await client.post(
        f"{API}/messages",
        json={"order_id": live["id"], "receiver_id": market.seller.id, "content": "Hi"},
        headers=h["buyer"],
    )
    assert message.status_code == 201, message.text
    disputed = await place_order(client, market, "active")
    await client.post(f"{API}/orders/{disputed['id']}/dispute", json={"reason": "Late"}, headers=h["buyer"])
    dispute = (await client.get(f"{API}/admin/disputes", headers=h["admin"])).json()["items"][0]
    unpaid = await place_order(client, market, "pending_payment")
    pending_checkout = (await client.post(f"{API}/orders/{unpaid['id']}/checkout", headers=h["buyer"])).json()
    notification_id = await db.scalar(
        select(Notification.id).where(Notification.user_id == market.seller.id).limit(1)
    )

    ids: dict[str, Any] = {
        "gig_id": market.gig["id"],
        "package_id": market.package_id,
        "category_id": market.category["id"],
        "order_id": live["id"],
        "review_id": review.json()["id"],
        "message_id": message.json()["id"],
        "notification_id": notification_id,
        "dispute_id": dispute["id"],
        "user_id": market.buyer.id,
        "seller_id": market.seller.id,
        "refund_id": 1,
        "report_id": 1,
        "error_id": 1,
        "provider_payment_id": payment_id(pending_checkout),
    }
    bodies: dict[tuple[str, str], Any] = {
        ("POST", "/auth/change-password"): {"current_password": "x", "new_password": "long-enough-1"},
        ("PATCH", "/users/me/profile"): {"bio": "Hi"},
        ("POST", "/categories"): {"name": "New", "slug": "new"},
        ("PATCH", "/categories/{category_id}"): {"name": "Renamed"},
        ("POST", "/gigs"): {"category_id": market.category["id"], **GIG_PAYLOAD},
        ("PATCH", "/gigs/{gig_id}"): {"title": "Hijacked title"},
        ("PATCH", "/gigs/{gig_id}/status"): {"status": "paused"},
        ("POST", "/gigs/{gig_id}/packages"): {
            "type": "standard",
            "title": "Standard",
            "description": "Two",
            "price": 100,
            "delivery_time_days": 2,
        },
        ("PATCH", "/gigs/{gig_id}/packages/{package_id}"): {"price": 1},
        ("POST", "/orders"): {"gig_id": market.gig["id"], "package_id": market.package_id},
        ("PATCH", "/orders/{order_id}"): {"requirements": "changed"},
        ("POST", "/orders/{order_id}/deliver"): {"delivery_message": "Done"},
        ("POST", "/orders/{order_id}/revision"): {"revision_message": "Again"},
        ("POST", "/orders/{order_id}/cancel"): {"reason": "Bye"},
        ("POST", "/orders/{order_id}/dispute"): {"reason": "Bad"},
        ("POST", "/messages"): {"order_id": live["id"], "receiver_id": market.seller.id, "content": "Hi"},
        ("POST", "/reviews"): {"order_id": done["id"], "rating": 1},
        ("PATCH", "/reviews/{review_id}"): {"rating": 1},
        ("POST", "/reviews/{review_id}/response"): {"response": "Thanks"},
        ("POST", "/reports"): {"target_type": "gig", "target_id": market.gig["id"], "reason": "other"},
        ("POST", "/admin/reports/{report_id}/resolve"): {"status": "resolved", "resolution": "x"},
        ("POST", "/admin/gigs/{gig_id}/reject"): {"reason": "No"},
        ("POST", "/admin/disputes/{dispute_id}/resolve"): {"outcome": "refund", "resolution": "x"},
        ("POST", "/admin/users/{user_id}/suspend"): {"reason": "x"},
        ("POST", "/payments/fake/{provider_payment_id}"): {"outcome": "succeeded"},
    }

    failures = []
    for (method, template), denied in DENIED.items():
        url = API + template.format(**ids)
        for role, expected in denied.items():
            response = await client.request(method, url, json=bodies.get((method, template)), headers=h[role])
            if response.status_code != expected:
                failures.append(
                    f"{role:6} {method} {template}: {response.status_code} (want {expected}) "
                    + response.text[:80]
                )
    assert not failures, "\n".join(failures)

    # Nothing above changed the shared objects.
    order = await client.get(f"{API}/orders/{live['id']}", headers=h["buyer"])
    assert order.json()["status"] == "delivered"
    gig = await client.get(f"{API}/gigs/{market.gig['id']}")
    assert (gig.json()["status"], gig.json()["title"]) == ("active", market.gig["title"])
