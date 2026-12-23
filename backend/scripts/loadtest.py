"""Load test: search, gig pages and checkout against a running API, judged against a target.

    POSTGRES_DB=usta_load venv/bin/alembic upgrade head
    POSTGRES_DB=usta_load venv/bin/python -m scripts.loadtest seed --gigs 5000
    # the API under test, on the same database, without rate limits (one machine plays everyone):
    POSTGRES_DB=usta_load RATE_LIMIT_ENABLED=false LOG_LEVEL=WARNING venv/bin/uvicorn main:app --port 8030
    venv/bin/python -m scripts.loadtest run --base-url http://localhost:8030 --users 50 --duration 60

Each simulated user repeats: search (60%), open a gig (30%) or buy one with the fake payment
provider (10%), pausing about a second in between like a person would. The run fails (exit 1)
when a 95th percentile is over its target or any request fails. Seeding refuses any database
whose name does not end in "_load".
"""

import argparse
import asyncio
import random
import statistics
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

import httpx

API = "/api/v1"
PASSWORD = "load-test-password-not-secret"
BUYERS = 100
# 95th percentile targets, milliseconds. Checkout is four calls end to end.
TARGET_P95_MS = {"search": 300.0, "gig page": 300.0, "checkout": 1000.0}

WORDS = (
    "логотип дизайн сайт лендинг перевод текст реклама instagram баннер иллюстрация видео монтаж "
    "фото ретушь презентация бренд упаковка карточки маркетплейс wildberries ozon telegram бот "
    "кыргызский русский английский копирайтинг seo таргет smm 3d анимация музыка озвучка резюме "
    "сүрөт котормо жарнама сайт түзүү долбоор бизнес план кафе дүкөн мектеп курс сабак"
).split()
# Description padding that contains none of WORDS, so a search word matches about one gig in
# eight, as in a real catalogue (descriptions full of search words would make every search
# match most gigs).
FILLER = (
    "обсудим задачу заранее уточню детали покажу черновик внесу правки делаю аккуратно и в срок "
    "опыт больше пяти лет клиенты из Бишкека Оша Каракола пишите вопросы отвечаю быстро цена зависит "
    "от объёма срочные заказы по договорённости исходники передаю после оплаты"
).split()
assert not any(word in filler.lower() for word in WORDS for filler in FILLER), (
    "filler must not match searches"
)


# --- seeding -------------------------------------------------------------------------------


async def seed(gigs: int) -> None:
    from sqlalchemy import func, select

    from app.core.config import settings
    from app.core.security import hash_password
    from app.db.session import async_session_maker, engine
    from app.domain.marketplace import Category, Gig, GigPackage, GigStatus, PackageType
    from app.domain.user import Profile, User, UserRole, UserStatus

    if not settings.POSTGRES_DB.endswith("_load"):
        sys.exit(f"Refusing to seed {settings.POSTGRES_DB!r}: the database name must end in _load")
    rng = random.Random(42)
    hashed = hash_password(PASSWORD)

    def user(email: str, role: UserRole) -> User:
        new = User(email=email, password_hash=hashed, role=role, status=UserStatus.ACTIVE, is_verified=True)
        new.profile = Profile(full_name=email.split("@")[0], languages=["ru", "ky"])
        return new

    async with async_session_maker() as db:
        if await db.scalar(select(func.count(Gig.id))):
            sys.exit("Already seeded")
        categories = [Category(name=f"Категория {i}", slug=f"category-{i}", sort_order=i) for i in range(12)]
        sellers = [user(f"seller{i}@load.test", UserRole.SELLER) for i in range(max(gigs // 20, 1))]
        buyers = [user(f"buyer{i}@load.test", UserRole.BUYER) for i in range(BUYERS)]
        db.add_all([*categories, *sellers, *buyers])
        await db.flush()
        for start in range(0, gigs, 500):
            for _ in range(start, min(start + 500, gigs)):
                title = " ".join(rng.sample(WORDS, 4)).capitalize()
                gig = Gig(
                    seller_id=rng.choice(sellers).id,
                    category_id=rng.choice(categories).id,
                    title=f"Сделаю: {title}",
                    short_description=title,
                    description=" ".join(
                        rng.sample(FILLER, 25) + rng.sample(WORDS, 2) + rng.sample(FILLER, 10)
                    ),
                    status=GigStatus.ACTIVE if rng.random() < 0.9 else GigStatus.DRAFT,
                    delivery_time_days=rng.randint(1, 14),
                    tags=rng.sample(WORDS, 3),
                    rating=round(rng.uniform(3.5, 5.0), 1) if rng.random() < 0.6 else 0.0,
                    review_count=rng.randint(0, 40),
                )
                price = rng.randint(5, 500) * 10_000
                gig.packages = [
                    GigPackage(
                        type=kind,
                        title=kind.value.title(),
                        description="Что входит в пакет",
                        price=price * (i + 1),
                        currency=settings.CURRENCY,
                        delivery_time_days=gig.delivery_time_days + i,
                        revisions=i + 1,
                        features=[],
                        sort_order=i,
                    )
                    for i, kind in enumerate(
                        [PackageType.BASIC, PackageType.STANDARD, PackageType.PREMIUM][: rng.randint(1, 3)]
                    )
                ]
                db.add(gig)
            await db.flush()
        await db.commit()
    await engine.dispose()
    print(f"Seeded {gigs} gigs, {len(sellers)} sellers, {BUYERS} buyers ({PASSWORD!r})")


# --- the run -------------------------------------------------------------------------------


@dataclass
class Results:
    times: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    errors: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))

    def record(self, name: str, started: float, error: str | None = None) -> None:
        if error:
            self.errors[name].append(error)
        else:
            self.times[name].append((time.perf_counter() - started) * 1000)


def _check(response: httpx.Response) -> httpx.Response:
    if response.status_code >= 400:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: {response.status_code}")
    return response


async def search(client: httpx.AsyncClient, rng: random.Random) -> list[int]:
    params: dict[str, str | int] = {"page": rng.choice([1, 1, 1, 2, 3])}
    if rng.random() < 0.7:
        params["query"] = rng.choice(WORDS)
    if rng.random() < 0.4:
        params["category_id"] = rng.randint(1, 12)
    if rng.random() < 0.3:
        params["sort_by"] = rng.choice(["price_asc", "price_desc", "rating", "newest"])
    if rng.random() < 0.2:
        params["max_price"] = rng.randint(10, 300) * 10_000
    body = _check(await client.get(f"{API}/gigs", params=params)).json()
    return [item["id"] for item in body["items"]]


async def gig_page(client: httpx.AsyncClient, gig_id: int) -> dict[str, object]:
    gig, _ = await asyncio.gather(
        client.get(f"{API}/gigs/{gig_id}"), client.get(f"{API}/reviews/gig/{gig_id}")
    )
    return dict(_check(gig).json())


async def checkout(client: httpx.AsyncClient, token: str, gig: dict[str, object]) -> None:
    auth = {"Authorization": f"Bearer {token}"}
    package = gig["packages"][0]  # type: ignore[index]
    order = _check(
        await client.post(
            f"{API}/orders",
            json={"gig_id": gig["id"], "package_id": package["id"], "requirements": "Load test"},
            headers={**auth, "Idempotency-Key": uuid.uuid4().hex},
        )
    ).json()
    payment = _check(await client.post(f"{API}/orders/{order['id']}/checkout", headers=auth)).json()
    provider_id = parse_qs(urlsplit(payment["checkout_url"]).query)["payment"][0]
    _check(
        await client.post(f"{API}/payments/fake/{provider_id}", json={"outcome": "succeeded"}, headers=auth)
    )


async def virtual_user(base_url: str, number: int, deadline: float, results: Results) -> None:
    rng = random.Random(number)
    async with httpx.AsyncClient(base_url=base_url, timeout=30) as client:
        login = await client.post(
            f"{API}/auth/login", data={"username": f"buyer{number % BUYERS}@load.test", "password": PASSWORD}
        )
        token = _check(login).json()["access_token"]
        seen: list[int] = []
        while time.monotonic() < deadline:
            roll = rng.random()
            name = "search" if roll < 0.6 or not seen else "gig page" if roll < 0.9 else "checkout"
            started = time.perf_counter()
            try:
                if name == "search":
                    seen = (await search(client, rng)) or seen
                elif name == "gig page":
                    await gig_page(client, rng.choice(seen))
                else:
                    gig = await gig_page(client, rng.choice(seen))
                    await checkout(client, token, gig)
                results.record(name, started)
            except (httpx.HTTPError, RuntimeError, KeyError) as exc:
                results.record(name, started, str(exc) or type(exc).__name__)
            await asyncio.sleep(rng.uniform(0.5, 1.5))


def percentile(values: list[float], share: float) -> float:
    return (
        statistics.quantiles(values, n=100, method="inclusive")[int(share * 100) - 1]
        if len(values) > 1
        else values[0]
    )


async def run(base_url: str, users: int, duration: int, ramp: int, errors_only: bool = False) -> bool:
    results = Results()
    deadline = time.monotonic() + duration
    started = time.perf_counter()

    async def delayed(number: int) -> None:
        await asyncio.sleep(ramp * number / users)
        await virtual_user(base_url, number, deadline, results)

    await asyncio.gather(*(delayed(n) for n in range(users)))
    elapsed = time.perf_counter() - started
    total = sum(len(t) for t in results.times.values())
    print(f"{users} users for {duration}s: {total} actions, {total / elapsed:.1f} per second")
    columns = ("count", "errors", "p50 ms", "p95 ms", "p99 ms", "max ms")
    print(
        f"{'action':10} "
        + " ".join(f"{c:>6}" if "ms" not in c else f"{c:>8}" for c in columns)
        + "  target p95"
    )
    ok = True
    for name, target in TARGET_P95_MS.items():
        times, errors = results.times.get(name, []), results.errors.get(name, [])
        if not times:
            print(f"{name:10} {0:>6} {len(errors):>6}")
            ok = False
            continue
        p95 = percentile(times, 0.95)
        passed = (errors_only or p95 <= target) and not errors
        ok &= passed
        print(
            f"{name:10} {len(times):>6} {len(errors):>6} {percentile(times, 0.5):>8.0f} {p95:>8.0f} "
            f"{percentile(times, 0.99):>8.0f} {max(times):>8.0f}  {target:.0f} {'✓' if passed else '✘'}"
        )
        for error in sorted(set(errors))[:5]:
            print(f"    {error}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m scripts.loadtest")
    commands = parser.add_subparsers(dest="command", required=True)
    seeding = commands.add_parser("seed", help="fill a *_load database with gigs, sellers and buyers")
    seeding.add_argument("--gigs", type=int, default=5000)
    running = commands.add_parser("run", help="simulate users against a running API")
    running.add_argument("--base-url", default="http://localhost:8030")
    running.add_argument("--users", type=int, default=50)
    running.add_argument("--duration", type=int, default=60, help="seconds")
    running.add_argument("--ramp", type=int, default=10, help="seconds to start all users")
    running.add_argument("--errors-only", action="store_true", help="fail on errors, not latency (CI)")
    args = parser.parse_args()
    if args.command == "seed":
        asyncio.run(seed(args.gigs))
    else:
        ok = asyncio.run(run(args.base_url, args.users, args.duration, args.ramp, args.errors_only))
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
