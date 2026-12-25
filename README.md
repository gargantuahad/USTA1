# Usta

A freelance services marketplace (gigs, packages, orders with escrow, reviews, messaging). The pilot launches in **Kyrgyzstan** (prices in som, Russian and Kyrgyz), followed by other CIS countries.

> **Status: early development.** The API runs and is tested end to end (auth, orders, escrow, refunds, payouts, moderation, admin tools), but it is **not connected to a real payment provider yet**: a built-in fake provider stands in (see [ROADMAP.md](ROADMAP.md), Phase 3). A test version runs at <https://usta-kg.vercel.app>. The web app covers the whole marketplace (search, gig pages, ordering and paying, order chat, seller and admin screens) in Russian, Kyrgyz and English.

| Part | Stack | Folder |
|---|---|---|
| API | FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL | [`backend/`](backend) |
| Web | Next.js 16 (App Router), TypeScript, Tailwind CSS 4, shadcn/ui | [`frontend/`](frontend) |

See [ARCHITECTURE.md](ARCHITECTURE.md) for the rules of the codebase, [ROADMAP.md](ROADMAP.md) for the audit and the plan to production, [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for configuration, releases, backups and capacity, [docs/VERCEL.md](docs/VERCEL.md) for the free pilot on Vercel, [docs/RUNBOOKS.md](docs/RUNBOOKS.md) for what to do when something goes wrong, and [docs/SECURITY-CHECKLIST.md](docs/SECURITY-CHECKLIST.md) for the security self-check.

## Everything at once, with Docker

```bash
docker compose up --build     # needs Docker Compose v2 ("docker compose", not docker-compose 1.x)
```

This builds the production images and starts PostgreSQL, Redis, the API, the background worker,
the site and Mailpit (catches outgoing email): the site is on http://localhost:3000, the API docs
on http://localhost:8000/docs, the mailbox on http://localhost:8025. Add demo data with
`docker compose run --rm -e DEMO_PASSWORD=choose-one api python -m app.cli seed-demo`. To work on
the code with live reload, run the parts directly as below.

## Prerequisites

- Python 3.12
- Node.js 22 or newer, and npm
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

**Payments locally.** Orders start as `pending_payment`. `POST /api/v1/orders/{id}/checkout` returns a checkout link; with the fake provider, the buyer "pays" by calling `POST /api/v1/payments/fake/{payment_id}` (the `payment` value in that link). That sends a signed webhook through the same code a real provider would use.

**Background worker** (order timeouts, refunds, payouts, daily reconciliation). Run it next to the API:

```bash
venv/bin/python -m app.worker            # all jobs, on their schedules
venv/bin/python -m app.worker list       # what runs and how often
venv/bin/python -m app.worker run reconcile_books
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
cp .env.example .env.local   # API_URL points at the backend above
npm run dev
```

The site runs on http://localhost:3000 and redirects to a language: `/ru`, `/ky` or `/en`.
See [frontend/README.md](frontend/README.md) for the code layout and scripts.

**Demo data.** To click around with sample accounts and gigs, seed a local database (this
refuses to run on staging or production):

```bash
cd backend
DEMO_PASSWORD='choose-one' venv/bin/python -m app.cli seed-demo
```

This creates `buyer@demo.usta.kg` and `seller@demo.usta.kg` with that password, four
categories and four published gigs. Add an admin with `app.cli create-admin`. New sign-ups
need email confirmation: without SMTP settings the confirmation link is printed in the API log.
Payments use the built-in fake provider: its checkout page has "Pay" and "Decline" buttons.

**End-to-end tests.** Playwright drives a real browser through buying, paying, delivering,
reviewing, moderation and a dispute, and checks every screen for accessibility problems (axe)
and Content-Security-Policy violations. Start the API and the site on a seeded database, then:

```bash
cd frontend
npx playwright install chromium            # once
E2E_BASE_URL=http://localhost:3000 E2E_PASSWORD='choose-one' E2E_ADMIN_PASSWORD='admin-password' npm run test:e2e
```

CI runs the same tests against a fresh database and the production build on every push, then a
Lighthouse budget for the public pages (`npm run lighthouse`).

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
    application/        business rules: order state machine, ledger, payments
    infrastructure/     email, payment providers, file storage (local, S3 or Vercel Blob)
    worker.py           background jobs
    db/                 engine, session, base model
  alembic/              migrations
  tests/                pytest suite (needs PostgreSQL)
  main.py               FastAPI app
  scripts/              export_openapi.py (schema for the frontend's typed client), loadtest.py
frontend/
  src/app/              Next.js routes (every page under [lang]/)
  src/views, widgets, features, entities, shared
                        Feature-Sliced Design layers (see frontend/README.md)
  e2e/                  Playwright browser tests
  openapi.json          the API schema the typed client is generated from
ops/                    backup.sh and restore-drill.sh (see docs/DEPLOYMENT.md)
docs/DEPLOYMENT.md      configuration, releases and rollback, backups, capacity
docs/VERCEL.md          the free pilot on Vercel (vercel.json): releases, settings, backups
docs/RUNBOOKS.md        incidents: payments, stuck orders, disputes, reports, data deletion
docker-compose.yml      the whole stack locally, from the production images
```
