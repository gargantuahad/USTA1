"""Operator commands. Usage:

    venv/bin/python -m app.cli create-admin admin@example.com --name "Support"
    DEMO_PASSWORD=... venv/bin/python -m app.cli seed-demo     # local and test databases only
    venv/bin/python -m app.cli seed-categories                 # the starter categories
    venv/bin/python -m app.cli reset-link user@example.com     # a one-time password reset link
    venv/bin/python -m app.cli check-books    # exit 1 if the ledger disagrees with itself or the orders

The password is read from a prompt, or from the ADMIN_PASSWORD environment variable when there
is no terminal (deploy scripts). Admin accounts can only be created this way, never via the API.
"""

import argparse
import asyncio
import getpass
import os
import sys
from collections.abc import Coroutine
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.accounts import CannotErase, erase_account, find_account
from app.application.auth_tokens import issue_user_token
from app.application.emails import reset_link
from app.application.ledger import reconcile
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import async_session_maker, engine
from app.domain.marketplace import Category, Gig, GigPackage, GigStatus, PackageType
from app.domain.user import Profile, TokenPurpose, User, UserRole, UserStatus
from app.schemas.common import Language

# (slug, Russian, Kyrgyz, English). Admins change them later under Admin > Categories.
STARTER_CATEGORIES = [
    ("design", "Дизайн", "Дизайн", "Design"),
    ("development", "Разработка", "Программалоо", "Programming"),
    ("writing", "Тексты и переводы", "Текст жана котормо", "Writing and translation"),
    ("marketing", "Маркетинг", "Маркетинг", "Marketing"),
    ("video", "Видео и анимация", "Видео жана анимация", "Video and animation"),
    ("audio", "Музыка и озвучка", "Музыка жана үн коштоо", "Music and voice-over"),
    ("business", "Бизнес и документы", "Бизнес жана документтер", "Business and documents"),
    ("education", "Обучение", "Окутуу", "Tutoring"),
]
DEMO_GIGS = [
    # Prices in tyiyn: 300_000 is 3 000 som.
    ("design", "Сделаю логотип для вашего бизнеса", ["логотип", "брендинг"], 300_000),
    ("development", "Создам лендинг на Next.js", ["сайт", "лендинг"], 2_000_000),
    ("writing", "Переведу текст с русского на кыргызский", ["перевод", "кыргызский"], 100_000),
    ("marketing", "Настрою рекламу в Instagram", ["smm", "реклама"], 800_000),
]


def _user(email: str, name: str, role: UserRole, password_hash: str) -> User:
    user = User(
        email=email, password_hash=password_hash, role=role, status=UserStatus.ACTIVE, is_verified=True
    )
    user.profile = Profile(full_name=name, languages=["ru", "ky"])
    return user


async def _add_categories(db: AsyncSession) -> int:
    """Add the starter categories that are missing. Existing ones keep whatever admins changed."""
    existing = set(await db.scalars(select(Category.slug)))
    missing = [row for row in enumerate(STARTER_CATEGORIES) if row[1][0] not in existing]
    db.add_all(
        Category(slug=slug, name=ru, translations={"ky": ky, "en": en}, sort_order=order)
        for order, (slug, ru, ky, en) in missing
    )
    await db.flush()
    return len(missing)


async def seed_categories() -> str:
    async with async_session_maker() as db:
        added = await _add_categories(db)
        await db.commit()
        return f"Added {added} categories"


async def password_reset_link(email: str, lang: Language) -> str:
    """For people who write to support while emails are off, or lost access to their mailbox."""
    async with async_session_maker() as db:
        user = await db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            sys.exit(f"No account with the email {email}")
        token = await issue_user_token(db, user, TokenPurpose.RESET_PASSWORD)
        await db.commit()
        return reset_link(token, lang)


async def erase_user(email: str) -> str:
    async with async_session_maker() as db:
        user = await find_account(db, email)
        if user is None:
            sys.exit(f"No account with the email {email}")
        try:
            await erase_account(db, user)
        except CannotErase as problem:
            sys.exit(f"Not erased: {problem}")
        await db.commit()
        return f"Erased account {user.id}"


async def seed_demo(password: str) -> str:
    """Verified demo accounts (seller@demo.usta.kg, buyer@demo.usta.kg) and published gigs, for
    trying the site locally and for the end-to-end tests. Idempotent."""
    async with async_session_maker() as db:
        if await db.scalar(select(User.id).where(User.email == "seller@demo.usta.kg")):
            return "Demo data already present"
        await _add_categories(db)
        categories = {category.slug: category for category in await db.scalars(select(Category))}
        hashed = hash_password(password)
        seller = _user("seller@demo.usta.kg", "Айпери Токтогулова", UserRole.SELLER, hashed)
        db.add_all([seller, _user("buyer@demo.usta.kg", "Нурлан Асанов", UserRole.BUYER, hashed)])
        await db.flush()
        for slug, title, tags, price in DEMO_GIGS:
            gig = Gig(
                seller_id=seller.id,
                category_id=categories[slug].id,
                title=title,
                short_description=title,
                description=f"{title}. Обсудим задачу, покажу черновик, внесу правки.",
                status=GigStatus.ACTIVE,
                delivery_time_days=3,
                tags=tags,
            )
            gig.packages = [
                GigPackage(
                    type=PackageType.BASIC,
                    title="Базовый",
                    description="Основной вариант",
                    price=price,
                    currency=settings.CURRENCY,
                    delivery_time_days=3,
                    revisions=1,
                    features=["1 вариант"],
                    sort_order=0,
                ),
                GigPackage(
                    type=PackageType.STANDARD,
                    title="Стандарт",
                    description="Больше вариантов",
                    price=price * 2,
                    currency=settings.CURRENCY,
                    delivery_time_days=5,
                    revisions=3,
                    features=["3 варианта"],
                    sort_order=1,
                ),
            ]
            db.add(gig)
        await db.commit()
        return f"Seeded {len(STARTER_CATEGORIES)} categories, 2 users and {len(DEMO_GIGS)} gigs"


async def create_admin(email: str, name: str, password: str) -> str:
    async with async_session_maker() as db:
        existing = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
        if existing is not None:
            existing.role = UserRole.ADMIN
            existing.status = UserStatus.ACTIVE
            existing.is_verified = True
            await db.commit()
            return f"Promoted existing user {email} to admin"
        user = User(
            email=email.lower(),
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
            status=UserStatus.ACTIVE,
            is_verified=True,
        )
        user.profile = Profile(full_name=name, languages=[])
        db.add(user)
        await db.commit()
        return f"Created admin {email}"


def _read_password() -> str:
    from_env = os.environ.get("ADMIN_PASSWORD")
    if from_env:
        return from_env
    if not sys.stdin.isatty():
        sys.exit("No terminal: set ADMIN_PASSWORD")
    password = getpass.getpass("Password (min 12 characters): ")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    return password


async def check_books() -> bool:
    """Print the ledger balances (in tyiyn) and every disagreement with orders, refunds and
    payouts. The worker runs the same check daily; this is for incidents and restore drills."""
    async with async_session_maker() as db:
        report = await reconcile(db)
    for name, amount in sorted(report.balances.items()):
        print(f"{name:40} {amount:>16}")
    for problem in report.problems:
        print(f"PROBLEM: {problem}")
    print("The books balance." if report.ok else f"{len(report.problems)} problem(s) in the books.")
    return report.ok


async def _with_engine[T](work: Coroutine[Any, Any, T]) -> T:
    try:
        return await work
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create an admin, or promote an existing user")
    admin.add_argument("email")
    admin.add_argument("--name", default="Admin")
    commands.add_parser("seed-demo", help="demo users and gigs (never on staging or production)")
    commands.add_parser("seed-categories", help="add the starter categories that are missing")
    reset = commands.add_parser("reset-link", help="print a password reset link to give to its owner")
    reset.add_argument("email")
    reset.add_argument("--lang", choices=["ru", "ky", "en"], default="ru")
    erase = commands.add_parser("erase-user", help="erase an account at its owner's request (for good)")
    erase.add_argument("email")
    commands.add_parser("check-books", help="check the ledger against itself and the orders")
    args = parser.parse_args(argv)

    if args.command == "check-books":
        sys.exit(0 if asyncio.run(_with_engine(check_books())) else 1)

    if args.command == "seed-categories":
        print(asyncio.run(_with_engine(seed_categories())))

    if args.command == "reset-link":
        print(asyncio.run(_with_engine(password_reset_link(args.email, args.lang))))

    if args.command == "erase-user":
        if input("This cannot be undone. Type the email again: ").strip() != args.email:
            sys.exit("The addresses differ; nothing was changed")
        print(asyncio.run(_with_engine(erase_user(args.email))))

    if args.command == "seed-demo":
        if settings.is_deployed:
            sys.exit(f"Refusing to seed demo data in {settings.ENVIRONMENT}")
        demo_password = os.environ.get("DEMO_PASSWORD", "")
        if len(demo_password) < 8:
            sys.exit("Set DEMO_PASSWORD (at least 8 characters) for the demo accounts")
        print(asyncio.run(_with_engine(seed_demo(demo_password))))

    if args.command == "create-admin":
        password = _read_password()
        if len(password) < 12:
            sys.exit("Admin passwords must be at least 12 characters")
        print(asyncio.run(_with_engine(create_admin(args.email, args.name, password))))


if __name__ == "__main__":
    main()
