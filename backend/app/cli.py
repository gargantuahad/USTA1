"""Operator commands. Usage:

    venv/bin/python -m app.cli create-admin admin@example.com --name "Support"

The password is read from a prompt, or from the ADMIN_PASSWORD environment variable when there
is no terminal (deploy scripts). Admin accounts can only be created this way, never via the API.
"""

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import async_session_maker, engine
from app.domain.user import Profile, User, UserRole, UserStatus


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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create an admin, or promote an existing user")
    admin.add_argument("email")
    admin.add_argument("--name", default="Admin")
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        password = _read_password()
        if len(password) < 12:
            sys.exit("Admin passwords must be at least 12 characters")

        async def run() -> None:
            try:
                print(await create_admin(args.email, args.name, password))
            finally:
                await engine.dispose()

        asyncio.run(run())


if __name__ == "__main__":
    main()
