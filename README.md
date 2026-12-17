# Usta

A freelance services marketplace (gigs, packages, orders with escrow, reviews, messaging) for Kazakhstan and Central Asia.

> **Status: early development, not runnable end to end yet.** The API does not start yet (see [ROADMAP.md](ROADMAP.md), Phase 1), and the frontend is still the Next.js starter page.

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
venv/bin/pip install -r requirements.txt
cp .env.example .env        # then edit the values, especially SECRET_KEY and the database password
venv/bin/alembic upgrade head
venv/bin/uvicorn main:app --reload
```

Once the API boots it serves on http://localhost:8000, with interactive docs at http://localhost:8000/docs.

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
    api/v1/endpoints/   HTTP routes
    domain/             SQLAlchemy models
    schemas/            Pydantic request and response models
    core/config.py      settings, read from backend/.env
    db/                 engine, session, base model
  alembic/              migrations
  main.py               FastAPI app
frontend/
  src/app/              Next.js App Router
  src/components/ui/    shadcn/ui components
```
