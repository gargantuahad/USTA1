# Usta

A freelance services marketplace (gigs, packages, orders with escrow, reviews, messaging) for Kazakhstan and Central Asia.

> **Status: early development.** The API runs and is tested (auth, orders, moderation, admin tools), but there are **no real payments yet** (see [ROADMAP.md](ROADMAP.md), Phase 3 onward). The frontend is still the Next.js starter page.

| Part | Stack | Folder |
|---|---|---|
| API | FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL | [`backend/`](backend) |
| Web | Next.js 16 (App Router), TypeScript, Tailwind CSS 4, shadcn/ui | [`frontend/`](frontend) |

See [ARCHITECTURE.md](ARCHITECTURE.md) for the rules of the codebase and [ROADMAP.md](ROADMAP.md) for the audit and the plan to production.

## Prerequisites

- Python 3.12
- Node.js 20 or newer, and npm
- PostgreSQL 16 (a local install, or Docker as shown below)

## Database

Use a local PostgreSQL, or start one with Docker:

```bash
docker run -d --name usta-db -p 5432:5432 -e POSTGRES_PASSWORD=change-me -e POSTGRES_DB=usta_marketplace postgres:16
```

## Backend

```bash
cd backend
python3.12 -m venv venv
venv/bin/pip install -r requirements-dev.txt   # or requirements.txt for runtime only
cp .env.example .env        # then edit the values, especially SECRET_KEY and the database password
venv/bin/alembic upgrade head
venv/bin/uvicorn main:app --reload
```

The API serves on http://localhost:8000, with interactive docs at http://localhost:8000/docs.

New accounts start as `pending_verification` and must confirm their email before they can log in. Without `SMTP_HOST`, the verification email (with its link) is printed in the API log, so locally you can copy the token from there and call `POST /api/v1/auth/verify-email`.

Create an admin account (admins cannot register through the API):

```bash
venv/bin/python -m app.cli create-admin you@example.com --name "Your Name"
```

**Checks** (the same ones CI runs):

```bash
venv/bin/ruff check . && venv/bin/ruff format --check .
venv/bin/mypy
venv/bin/pytest
```

The tests need a running PostgreSQL. They create and use a separate database, `usta_test` (override it with `TEST_POSTGRES_DB`), and never touch the database in `POSTGRES_DB`.

**Migrations:** the schema is managed by Alembic (`backend/alembic/versions/`). After changing models in `backend/app/domain/`:

```bash
venv/bin/alembic revision --autogenerate -m "describe the change"
venv/bin/alembic upgrade head
```

## Frontend

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

The app runs on http://localhost:3000. Other scripts: `npm run lint` and `npm run build`.

## Repository layout

```
backend/
  app/
    api/deps.py         auth and database dependencies
    api/v1/endpoints/   HTTP routes
    domain/             SQLAlchemy models
    schemas/            Pydantic request and response models
    core/config.py      settings, read from backend/.env
    core/security.py    password hashing (argon2) and JWTs
    db/                 engine, session, base model
  alembic/              migrations
  tests/                pytest suite (needs PostgreSQL)
  main.py               FastAPI app
frontend/
  src/app/              Next.js App Router
  src/components/ui/    shadcn/ui components
```
