# Technology Stack

Frontend

- Next.js 16 (App Router)
- TypeScript
- Tailwind CSS 4
- shadcn/ui (base-nova style, built on Base UI)

Backend

- FastAPI
- SQLAlchemy 2 (async) and Alembic
- Python 3.12 (the version of the current virtualenv; move to 3.13 deliberately, together with the dependency pins in `backend/requirements.txt`)

Database

- PostgreSQL

Rules

- Never use JavaScript.
- Always use TypeScript.
- Use functional React components.
- Follow Feature-Sliced Design. (Not set up yet: `frontend/src` still has the default layout. See ROADMAP.md, Phase 4.)
- Every API endpoint must be typed.
- Every component must have strict typing.
- The database schema changes only through Alembic migrations.
