"""Hosting without a worker or Redis, reports, the audit log, recorded errors, and login limits."""

import json
import ssl
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import cli, worker
from app.api.jobs_on_traffic import JobsOnTrafficMiddleware
from app.api.rate_limit import PostgresLimiter
from app.application.contact_filter import HIDDEN, hide_contacts
from app.application.errors import record_error
from app.core.config import Settings, settings
from app.db import connection
from app.domain.marketplace import Category
from app.domain.operations import ErrorEvent, JobRun
from app.domain.user import User, UserStatus
from app.infrastructure.email import DisabledEmailSender, get_email_sender
from app.infrastructure.storage import VercelBlobStorage
from app.utils.time import utcnow
from tests.conftest import PASSWORD, CapturingEmailSender, Market, auth_headers, create_user, place_order

API = settings.API_V1_STR


# --- Database address ----------------------------------------------------------------------


def test_database_url_wins_and_checks_the_certificate(monkeypatch: pytest.MonkeyPatch) -> None:
    hosted = "postgres://owner:p%40ss@db.example.com/app?sslmode=require&channel_binding=require"
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql://pooled.example.com/app")
    monkeypatch.setattr(settings, "DATABASE_URL_UNPOOLED", hosted)
    url, args = connection.async_connection()
    assert (url.drivername, url.host, url.password, url.query) == (
        "postgresql+asyncpg",
        "db.example.com",
        "p@ss",
        {},
    )
    assert args["ssl"].verify_mode == ssl.CERT_REQUIRED and args["ssl"].check_hostname
    url, args = connection.sync_connection()
    assert url.drivername == "postgresql+psycopg2" and args["sslmode"] == "verify-full"


def test_database_parts_may_hold_any_character() -> None:
    parts = Settings.model_validate({"POSTGRES_PASSWORD": "p@ss/w:rd%", "POSTGRES_SERVER": "db"})
    url = parts.database_url
    assert (url.password, url.host) == ("p@ss/w:rd%", "db")
    assert "p%40ss%2Fw" in url.render_as_string(hide_password=False)


# --- Rate limits in Postgres -----------------------------------------------------------------


async def test_postgres_limiter_counts_and_expires(db: AsyncSession) -> None:
    limiter = PostgresLimiter()
    assert await limiter.count("k", 60) == 0
    hits = [(await limiter.hit("k", 60))[0] for _ in range(3)]
    assert hits == [1, 2, 3] and await limiter.count("k", 60) == 3
    assert await limiter.count("other", 60) == 0
    assert 0 < (await limiter.hit("k", 60))[1] <= 60
    await limiter.ping()


# --- Login limits ----------------------------------------------------------------------------


async def _login(client: AsyncClient, email: str, password: str, address: str) -> int:
    response = await client.post(
        f"{API}/auth/login",
        data={"username": email, "password": password},
        headers={"X-Forwarded-For": address},
    )
    return response.status_code


@pytest.mark.usefixtures("rate_limits")
async def test_wrong_passwords_block_the_account_not_the_neighbours(
    client: AsyncClient, db: AsyncSession
) -> None:
    await create_user(db, "victim@example.com")
    await create_user(db, "neighbour@example.com")
    shared = "203.0.113.7"  # a mobile carrier's address
    assert [await _login(client, "victim@example.com", "wrong", shared) for _ in range(10)] == [401] * 10
    # Even the right password is refused now, from this address...
    assert await _login(client, "Victim@example.com", "correct-horse-battery", shared) == 429
    # ...but not from the owner's own, nor for others behind the same address.
    assert await _login(client, "victim@example.com", "correct-horse-battery", "203.0.113.9") == 200
    assert await _login(client, "neighbour@example.com", "correct-horse-battery", shared) == 200


@pytest.mark.usefixtures("rate_limits")
async def test_guessing_from_many_addresses_is_stopped(client: AsyncClient, db: AsyncSession) -> None:
    await create_user(db, "victim@example.com")
    codes = [await _login(client, "victim@example.com", "wrong", f"203.0.113.{i // 9}") for i in range(51)]
    assert codes[:50] == [401] * 50 and codes[50] == 429


# --- Pilot without emails --------------------------------------------------------------------


async def test_pilot_without_email(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, outbox: CapturingEmailSender
) -> None:
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", False)
    monkeypatch.setattr(settings, "ENVIRONMENT", "staging")
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    site = (await client.get(f"{API}/site")).json()
    assert (site["email_verification"], site["email_enabled"], site["test_payments"]) == (False, False, True)
    account = {"email": "new@example.com", "password": "long-enough-password", "full_name": "Новый"}
    created = await client.post(f"{API}/auth/register", json=account)
    assert created.status_code == 201 and created.json()["status"] == "active"
    assert not created.json()["is_verified"] and outbox.sent == []
    assert await _login(client, account["email"], account["password"], "203.0.113.7") == 200
    forgot = await client.post(f"{API}/auth/forgot-password", json={"email": account["email"]})
    assert forgot.status_code == 503
    # Links that open accounts are not written to the server's log.
    assert isinstance(get_email_sender(), DisabledEmailSender)

    link = await cli.password_reset_link("New@example.com", "ky")
    assert "/ky/reset-password?token=" in link
    changed = await client.post(
        f"{API}/auth/reset-password",
        json={"token": link.split("token=")[1], "new_password": "another-long-password"},
    )
    assert changed.status_code == 200


async def test_emails_follow_the_language(client: AsyncClient, outbox: CapturingEmailSender) -> None:
    account = {"email": "k@example.com", "password": "long-enough-password", "full_name": "К", "lang": "ky"}
    assert (await client.post(f"{API}/auth/register", json=account)).status_code == 201
    assert outbox.sent[-1].subject == "Почтаңызды ырастаңыз"
    assert f"{settings.FRONTEND_URL}/ky/verify-email?token=" in outbox.sent[-1].body


# --- Background jobs without a worker process ------------------------------------------------


@pytest.fixture
def one_job(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []

    async def job(provider: object) -> int:
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("second run fails")
        return 7

    monkeypatch.setattr(worker, "JOBS", {"probe": (job, 600)})
    return calls


async def _make_due(db: AsyncSession) -> None:
    await db.execute(update(JobRun).values(started_at=utcnow() - timedelta(seconds=601)))
    await db.commit()


async def test_due_jobs_run_once_per_interval(db: AsyncSession, one_job: list[int]) -> None:
    assert await worker.run_due_jobs() == {"probe": 7}
    assert await worker.run_due_jobs() == {}  # not due again yet
    await _make_due(db)
    assert await worker.run_due_jobs() == {}  # fails: recorded, not raised
    run = await db.scalar(select(JobRun).execution_options(populate_existing=True))
    assert run is not None and run.ok is False and "second run fails" in (run.error or "")
    assert await worker.run_due_jobs() == {} and len(one_job) == 2  # no retry storm


async def test_answered_requests_run_due_jobs(one_job: list[int]) -> None:
    order: list[str] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        order.append(f"answered after {len(one_job)} jobs")

    middleware = JobsOnTrafficMiddleware(app, every_seconds=60)
    for _ in range(3):
        await middleware({"type": "http"}, None, None)  # type: ignore[arg-type]
    assert order[0] == "answered after 0 jobs" and len(one_job) == 1


async def test_scheduler_entry_point(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, one_job: list[int]
) -> None:
    url = f"{API}/internal/jobs"
    assert (await client.get(url)).status_code == 404  # off without a secret
    monkeypatch.setattr(settings, "CRON_SECRET", "c" * 40)
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, headers={"Authorization": "Bearer wrong"})).status_code == 401
    ran = await client.get(url, headers={"Authorization": f"Bearer {'c' * 40}"})
    assert ran.json() == {"finished": {"probe": 7}}


async def test_clean_up_deletes_old_records(db: AsyncSession) -> None:
    await PostgresLimiter().hit("old", 1)
    await record_error("api", "old", "GET /x")
    await record_error("api", "new", "GET /x")
    await db.execute(
        update(ErrorEvent)
        .where(ErrorEvent.message == "old")
        .values(last_seen_at=utcnow() - timedelta(days=31))
    )
    await db.commit()
    await worker.run_job("clean_up")
    assert list(await db.scalars(select(ErrorEvent.message))) == ["new"]


# --- Photo storage on Vercel -------------------------------------------------------------------


async def test_vercel_blob_storage() -> None:
    calls: list[tuple[str, str, dict[str, str]]] = []
    base = "https://store.public.blob.vercel-storage.com"
    answers = [{"url": f"{base}/images/a.webp"}, None, {"url": "https://other.example/images/a.webp"}]

    class Pool:
        def request(self, method: str, url: str, body: bytes, headers: dict[str, str]) -> Any:
            calls.append((method, url, headers))
            return SimpleNamespace(status=200, data=json.dumps(answers[len(calls) - 1]).encode())

    storage = VercelBlobStorage("token", base, pool=Pool())
    await storage.put("images/a.webp", b"x", "image/webp")
    method, url, headers = calls[0]
    assert (method, url) == ("PUT", "https://vercel.com/api/blob?pathname=images%2Fa.webp")
    assert headers["Authorization"] == "Bearer token" and headers["x-vercel-blob-access"] == "public"
    await storage.delete("images/a.webp")
    assert calls[1][:2] == ("POST", "https://vercel.com/api/blob/delete")
    with pytest.raises(RuntimeError, match="MEDIA_PUBLIC_URL"):
        await storage.put("images/a.webp", b"x", "image/webp")


# --- Errors ------------------------------------------------------------------------------------


async def test_errors_are_counted_and_listed(client: AsyncClient, market: Market) -> None:
    for number in (17, 18):
        sent = await client.post(
            f"{API}/client-errors",
            json={"message": f"Cannot read order {number}", "path": f"/ru/orders/{number}?token=secret"},
        )
        assert sent.status_code == 204
    csp = {"csp-report": {"effective-directive": "img-src", "blocked-uri": "https://x.kg/a?b"}}
    assert (await client.post(f"{API}/csp-reports", content=json.dumps(csp))).status_code == 204
    assert (await client.post(f"{API}/csp-reports", content=b"[]")).status_code == 400
    errors = (await client.get(f"{API}/admin/errors", headers=market.h["admin"])).json()
    assert errors["total"] == 2
    browser = next(e for e in errors["items"] if e["source"] == "browser")
    assert browser["count"] == 2 and "secret" not in json.dumps(errors)
    gone = await client.delete(f"{API}/admin/errors/{browser['id']}", headers=market.h["admin"])
    assert gone.status_code == 204


# --- Contact details in messages -----------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Пишите +996 555 123 456",
        "мой номер 0555123456",
        "0 (555) 123-456",
        "звоните 8 777 123 45 67",
        "карта 4169 5853 1234 5678",
        "me.you+x@mail.example.kg пишите",
        "вот https://t.me/someone",
        "wa.me/996555123456",
        "телеграм: @some_one",
    ],
)
def test_contacts_are_hidden(text: str) -> None:
    cleaned, hidden = hide_contacts(text)
    assert hidden and HIDDEN in cleaned, cleaned


@pytest.mark.parametrize(
    "text",
    [
        "Сделаю за 1 500 000 сом до 05.01.2027 12:00",
        "Файлы: https://drive.google.com/file/d/0555123456789/view",
        "Размер 1920x1080, цвет #0055512345",
        "Заказ №12345, срок 25.12.2026 - 08.01.2027",
        "Настрою телеграм бот и рекламу в Instagram",
        "2026-12-25 10:30, 3 варианта, 100 000 знаков",
    ],
)
def test_ordinary_text_is_left_alone(text: str) -> None:
    assert hide_contacts(text) == (text, False)


async def test_chat_hides_contacts_and_labels_deliveries(client: AsyncClient, market: Market) -> None:
    order = await place_order(client, market, "active")
    sent = await client.post(
        f"{API}/messages",
        json={"order_id": order["id"], "receiver_id": market.seller.id, "content": "Тел. 0555 123 456"},
        headers=market.h["buyer"],
    )
    assert sent.json()["content"] == f"Тел. {HIDDEN}" and sent.json()["contacts_hidden"]
    await client.post(
        f"{API}/orders/{order['id']}/deliver", json={"delivery_message": "Готово"}, headers=market.h["seller"]
    )
    await client.post(
        f"{API}/orders/{order['id']}/revision",
        json={"revision_message": "Крупнее"},
        headers=market.h["buyer"],
    )
    chat = await client.get(f"{API}/messages/order/{order['id']}", headers=market.h["buyer"])
    assert [(m["kind"], m["content"]) for m in chat.json()[1:]] == [
        ("delivery", "Готово"),
        ("revision", "Крупнее"),
    ]


# --- Reports, audit log, overview ------------------------------------------------------------


async def test_report_flow(client: AsyncClient, market: Market) -> None:
    body = {"target_type": "gig", "target_id": market.gig["id"], "reason": "copied", "comment": "Моя работа"}
    created = await client.post(f"{API}/reports", json=body, headers=market.h["buyer"])
    assert created.status_code == 201, created.text
    again = await client.post(f"{API}/reports", json=body, headers=market.h["buyer"])
    assert again.status_code == 409
    own = await client.post(f"{API}/reports", json=body, headers=market.h["seller"])
    assert own.status_code == 400
    missing = await client.post(f"{API}/reports", json={**body, "target_id": 999}, headers=market.h["buyer"])
    assert missing.status_code == 404

    admin = market.h["admin"]
    inbox = (await client.get(f"{API}/notifications", headers=admin)).json()["items"]
    assert inbox[0]["type"] == "report_to_review" and inbox[0]["params"] == {"reason": "copied"}
    queue = (await client.get(f"{API}/admin/reports", headers=admin)).json()
    assert queue["total"] == 1
    item = queue["items"][0]
    assert (item["subject_name"], item["reporter_name"], item["excerpt"]) == (
        "Dana",
        "Arman",
        market.gig["title"],
    )
    resolve = f"{API}/admin/reports/{item['id']}/resolve"
    done = await client.post(resolve, json={"status": "dismissed", "resolution": "Своя"}, headers=admin)
    assert done.status_code == 200 and done.json()["status"] == "dismissed"
    assert (
        await client.post(resolve, json={"status": "resolved", "resolution": "x"}, headers=admin)
    ).status_code == 409
    # Closed, so it may be reported again.
    assert (await client.post(f"{API}/reports", json=body, headers=market.h["buyer"])).status_code == 201


async def test_only_the_receiver_reports_a_message(client: AsyncClient, market: Market) -> None:
    order = await place_order(client, market, "active")
    message = await client.post(
        f"{API}/messages",
        json={"order_id": order["id"], "receiver_id": market.seller.id, "content": "Грубость"},
        headers=market.h["buyer"],
    )
    body = {"target_type": "message", "target_id": message.json()["id"], "reason": "offensive"}
    for who, expected in (("other", 404), ("buyer", 404), ("seller", 201)):
        assert (await client.post(f"{API}/reports", json=body, headers=market.h[who])).status_code == expected
    queue = (await client.get(f"{API}/admin/reports", headers=market.h["admin"])).json()["items"]
    assert (queue[0]["excerpt"], queue[0]["order_id"]) == ("Грубость", order["id"])


async def test_admin_changes_are_audited(client: AsyncClient, market: Market) -> None:
    admin = market.h["admin"]
    await client.post(f"{API}/admin/gigs/{market.gig['id']}/reject", json={"reason": "Фото"}, headers=admin)
    await client.post(f"{API}/admin/users/{market.other.id}/suspend", json={"reason": "Спам"}, headers=admin)
    await client.post(f"{API}/admin/users/{market.other.id}/reactivate", headers=admin)
    log = (await client.get(f"{API}/admin/audit", headers=admin)).json()
    assert [e["action"] for e in log["items"]] == [
        "user.reactivate",
        "user.suspend",
        "gig.reject",
        "gig.approve",
        "category.create",
    ]
    assert log["items"][2]["details"]["reason"] == "Фото" and log["items"][0]["admin_name"] == "Admin"
    mine = (await client.get(f"{API}/gigs/mine", headers=market.h["seller"])).json()["items"]
    assert mine[0]["rejection_reason"] == "Фото"


async def test_overview(client: AsyncClient, market: Market) -> None:
    done = await place_order(client, market, "delivered")
    await client.post(f"{API}/orders/{done['id']}/approve", headers=market.h["buyer"])
    await place_order(client, market, "pending_payment")
    await worker.run_due_jobs()
    data = (await client.get(f"{API}/admin/overview", headers=market.h["admin"])).json()
    assert (data["buyers"], data["sellers"], data["published_gigs"]) == (1, 2, 1)
    assert data["orders_by_status"] == {"completed": 1, "pending_payment": 1}
    assert (data["completed_amount"], data["platform_revenue"]) == (1500000, 150000)
    assert {job["name"] for job in data["jobs"]} == set(worker.JOBS)
    assert all(job["ok"] and not job["late"] for job in data["jobs"]), data["jobs"]


# --- Categories --------------------------------------------------------------------------------


async def test_category_translations(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    admin, category = market.h["admin"], f"{API}/categories/{market.category['id']}"
    changed = await client.patch(category, json={"translations": {"ky": "Дизайн КГ"}}, headers=admin)
    assert changed.status_code == 200, changed.text
    listed = (await client.get(f"{API}/categories")).json()[0]
    assert listed["translations"] == {"ky": "Дизайн КГ", "en": None}
    await client.patch(category, json={"is_active": False}, headers=admin)
    assert (await client.get(f"{API}/categories")).json() == []
    assert len((await client.get(f"{API}/admin/categories", headers=admin)).json()) == 1

    assert await cli.seed_categories() == f"Added {len(cli.STARTER_CATEGORIES) - 1} categories"
    assert await cli.seed_categories() == "Added 0 categories"
    assert await db.scalar(select(func.count()).select_from(Category)) == len(cli.STARTER_CATEGORIES)


async def test_reactivation_without_email_verification(
    client: AsyncClient, market: Market, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", False)
    user = await create_user(db, "pilot@example.com")
    await db.execute(update(User).where(User.id == user.id).values(is_verified=False))
    await db.commit()
    url = f"{API}/admin/users/{user.id}"
    await client.post(f"{url}/suspend", json={"reason": "x"}, headers=market.h["admin"])
    back = await client.post(f"{url}/reactivate", headers=market.h["admin"])
    assert back.json()["status"] == UserStatus.ACTIVE
    assert await auth_headers(client, "pilot@example.com")


# --- Erasing an account ----------------------------------------------------------------------


async def test_erasing_an_account(client: AsyncClient, market: Market, db: AsyncSession) -> None:
    h = market.h
    order = await place_order(client, market)
    with pytest.raises(SystemExit, match=f"Order #{order['id']} is not finished"):
        await cli.erase_user("buyer@example.com")

    message = {"order_id": order["id"], "receiver_id": market.seller.id, "content": "Hello"}
    assert (await client.post(f"{API}/messages", json=message, headers=h["buyer"])).status_code == 201
    await client.post(
        f"{API}/orders/{order['id']}/deliver", json={"delivery_message": "Done"}, headers=h["seller"]
    )
    approved = await client.post(f"{API}/orders/{order['id']}/approve", headers=h["buyer"])
    assert approved.status_code == 200, approved.text
    with pytest.raises(SystemExit, match="Earnings are still waiting"):
        await cli.erase_user("seller@example.com")
    with pytest.raises(SystemExit, match="Admin accounts"):
        await cli.erase_user("admin@example.com")

    reason = {"reason": "Checking the audit log"}
    suspended = await client.post(
        f"{API}/admin/users/{market.buyer.id}/suspend", json=reason, headers=h["admin"]
    )
    assert suspended.status_code == 200
    assert await cli.erase_user("Buyer@example.com") == f"Erased account {market.buyer.id}"

    assert (await client.get(f"{API}/auth/me", headers=h["buyer"])).status_code in (401, 403)
    login = {"username": "buyer@example.com", "password": PASSWORD}
    assert (await client.post(f"{API}/auth/login", data=login)).status_code == 401
    # The seller keeps the order and the conversation, without the buyer's name.
    kept = (await client.get(f"{API}/orders/{order['id']}", headers=h["seller"])).json()
    assert kept["buyer"]["full_name"] == "Удалённый пользователь"
    users = await client.get(f"{API}/admin/users?query=deleted-", headers=h["admin"])
    assert [user["id"] for user in users.json()["items"]] == [market.buyer.id]
    audit_log = (await client.get(f"{API}/admin/audit", headers=h["admin"])).text
    assert "Checking the audit log" in audit_log and "buyer@example.com" not in audit_log
    assert await cli.check_books()

    # Someone who never sold anything: their gigs go too. The address can be used again.
    await cli.erase_user("other@example.com")
    again = {"email": "other@example.com", "password": "long-enough-password", "full_name": "New"}
    assert (await client.post(f"{API}/auth/register", json=again)).status_code == 201
