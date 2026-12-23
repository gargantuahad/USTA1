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
- Follow Feature-Sliced Design (`app > views > widgets > features > entities > shared`; ESLint enforces the boundaries). See `frontend/README.md`.
- The frontend calls the API only through the generated, typed client (`frontend/src/shared/api`). Regenerate it after every API change; CI fails on drift.
- Every visible string is translated (ru, ky, en). Access tokens live in memory only, never in browser storage.
- Every API endpoint must be typed.
- Every component must have strict typing.
- The database schema changes only through Alembic migrations.
- Every relationship is `lazy="raise"`: load what a response needs explicitly (`selectinload`).
- Order status changes only through `app/application/orders.py` (the transition table), with the row locked. Never assign `order.status` anywhere else.
- Every new API route must be added to the authorization matrix in `backend/tests/test_authz_matrix.py`.
- Money is an integer in the smallest currency unit. No floats. One currency per deployment (`CURRENCY`: KGS for the Kyrgyzstan pilot); the API rejects prices in any other.
- Money moves only through `app/application/ledger.py`: every event posts one balanced journal. Never edit or delete ledger entries; post a reversing journal instead.
- Orders become paid only from a verified provider webhook (`app/application/payments.py`), never from a client request.
