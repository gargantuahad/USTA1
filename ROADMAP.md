# USTA1: Audit and Roadmap to Production

_Audit date: 2026-12-18 · Commit audited: `2937987` (plus the staged `ARCHITECTURE.md`)_

## TL;DR

USTA1 is meant to be a services marketplace with gigs, packages, orders with escrow, reviews and messaging. The backend has a solid design on paper, but in its current state **it cannot start**. The frontend is still the untouched `create-next-app` starter page. Nothing has been deployed, there are no tests, no CI and no payment integration.

| Area | State | Verdict |
|---|---|---|
| Backend boots | ✅ Boots; 49 API tests pass; ruff and mypy (strict) are clean | Done |
| Data model and migration | ✅ Three migrations; `alembic check` finds no drift; check constraints on money and ratings | Done |
| Auth | ✅ Email verification, password reset, rotating refresh tokens with reuse detection, rate limits (Phase 2). Needs a real email provider | Done in code |
| Order and escrow logic | 🟡 Checkout, signed webhooks, double-entry ledger, refunds, payouts, worker, daily reconciliation (Phase 3), all against a **fake provider**. No real money moves until a provider is connected | Pick a provider |
| Frontend | 🟡 Whole marketplace UI in ru/ky/en (Phase 4): search, gig pages, ordering and test payments, order chat, seller and admin screens, image upload; unit, browser and accessibility tests in CI | Kyrgyz review by a native speaker |
| Tests / CI / deploy | 🟡 Docker images and a Compose stack; CI runs the browser tests against them. JSON logs, health checks, Sentry hooks, load test, backup and restore drill (Phase 5) | Test pilot live on Vercel; a paid host before real payments |
| Dependencies | ✅ All pinned; `pip-audit`, `npm audit` and Dependabot in CI. One accepted Pillow advisory (unused code path, no fix released) | Done |

**Recommended order:** ~~recover the lost files~~ (done) → ~~make the API boot~~ (done) → ~~fix security and the order state machine~~ (done) → integrate payments (code done; provider to choose) → ~~build the frontend MVP~~ (done) → set up infrastructure (test pilot live on Vercel) → private beta.

**Rough effort:** about **3 to 5 months for one full-time developer** (details in each phase). The frontend and payments are the two largest pieces.

---

## 0. Lost files: recovered (Phase 0, 2026-12-18)

On **2026-07-24 14:52:14** these five files were all truncated to 0 bytes at the same moment, and they were committed empty:

- `backend/app/domain/user.py`: the `User` and `Profile` ORM models
- `backend/app/domain/marketplace.py`: `Category`, `Gig`, `GigPackage`, `Order`, `Review`, `Message`, `Transaction`, `Favorite`, `Notification`, `Dispute`
- `backend/alembic/env.py`, `backend/alembic.ini`, `backend/.env`

**All five have been restored** from VS Code's local file history (the last saves, from 2026-07-23). The restored models match the field lists of the original compiled `.pyc` files, and `alembic check` finds no difference between them and the migration. A backup of every recovered version, plus the Copilot chat-editing snapshots, is in `../USTA1-recovery-backup/` (outside the repo, not in git).

The `.pyc` files mentioned in the first version of this document no longer hold the originals: running the audit's syntax check recompiled them from the empty sources.

---

## 1. Audit findings

### 1.1 Backend does not run (verified)

| # | Finding | Where |
|---|---|---|
| B1 | ✅ *Fixed in Phase 0 (files restored).* ORM model files are empty, so `from app.domain.user import User` fails and `main.py` cannot import. | `backend/app/domain/*.py` |
| B2 | ✅ *Fixed in Phase 1.* Endpoints import `app.domain.gig`, a module that has never existed. They also use `GigImage`, `GigFAQ` and `GigRequirement` models, which have no tables in the migration. Field names differ too: the code uses `view_count` and `package_type`, the schema has `views_count` and `type`. | [gigs.py:9](backend/app/api/v1/endpoints/gigs.py#L9), [orders.py:10](backend/app/api/v1/endpoints/orders.py#L10) |
| B3 | ✅ *Fixed in Phase 1.* `SyntaxError: parameter without a default follows parameter with a default` (the `db` dependency comes after `Query` defaults). | [categories.py:32](backend/app/api/v1/endpoints/categories.py#L32), [gigs.py:37](backend/app/api/v1/endpoints/gigs.py#L37), [reviews.py:108](backend/app/api/v1/endpoints/reviews.py#L108), [users.py:135](backend/app/api/v1/endpoints/users.py#L135) |
| B4 | ✅ *Fixed in Phase 1.* Pydantic forward references are never imported, so `model_rebuild()` raises at import time. | [schemas/order.py](backend/app/schemas/order.py) (`GigListItem`, `GigPackageResponse`, `UserResponse`), [schemas/marketplace.py](backend/app/schemas/marketplace.py) (`UserResponse`) |
| B5 | ✅ *Fixed in Phase 1.* Two competing schema modules (`schemas/gig.py` and `schemas/marketplace.py`) define the same classes with different fields. The enums are defined 3 to 4 times. | `backend/app/schemas/` |
| B6 | ✅ *Fixed in Phase 1.* Missing names cause runtime `NameError`s: `Profile` ([auth.py:116](backend/app/api/v1/endpoints/auth.py#L116)), `Notification` ([reviews.py:86](backend/app/api/v1/endpoints/reviews.py#L86), [messages.py:51](backend/app/api/v1/endpoints/messages.py#L51)), `datetime` ([reviews.py:299](backend/app/api/v1/endpoints/reviews.py#L299)), `Optional` ([gigs.py:36](backend/app/api/v1/endpoints/gigs.py#L36)). | |
| B7 | ✅ *Fixed in Phase 1.* **Password hashing crashes**: passlib 1.7.4 with bcrypt 5.0.0 raises `ValueError: password cannot be longer than 72 bytes` on the first hash, so every register and login fails. | [auth.py:20](backend/app/api/v1/endpoints/auth.py#L20) |
| B8 | ✅ *Fixed in Phase 1.* **Every authenticated request returns 401**: `sub` is encoded as an int, and python-jose rejects it on decode with `Subject must be a string`. A missing token raises `AttributeError`, which becomes a 500. | [auth.py:61-62](backend/app/api/v1/endpoints/auth.py#L61) |
| B9 | ✅ *Fixed in Phase 1.* Async lazy-loading: relationships such as `order.gig`, `current_user.profile` and `gig.packages` are accessed without being eagerly loaded. With async SQLAlchemy this raises `MissingGreenlet`. | [orders.py:280,338,390,447](backend/app/api/v1/endpoints/orders.py#L280), [messages.py:55](backend/app/api/v1/endpoints/messages.py#L55), [users.py:169-192](backend/app/api/v1/endpoints/users.py#L169) |
| B10 | ✅ *Manifest added in Phase 0 (`backend/requirements.txt`).* There is no dependency manifest (no `requirements.txt` or `pyproject.toml`); dependencies exist only inside `venv/`. The venv uses Python 3.12, while `ARCHITECTURE.md` says 3.13. | `backend/` |
| B11 | ✅ *Alembic restored in Phase 0; `create_all` removed in Phase 1.* Alembic config was empty, yet `init_db()` runs `create_all` on every startup. Two sources of truth for the schema will drift. | [session.py:28](backend/app/db/session.py#L28), [main.py:12](backend/main.py#L12) |
| B12 | ✅ *Fixed in Phase 1.* CORS origins are parsed as `AnyHttpUrl`, which adds a trailing slash (`http://localhost:3000/`). Browsers send the origin without it, so every cross-origin request from the frontend would be rejected. Fix with `str(origin).rstrip("/")`. | [main.py:30](backend/main.py#L30) |

### 1.2 Security

| # | Sev | Finding | Where |
|---|---|---|---|
| S1 | ✅ *Fixed in Phase 1.* 🔴 | **Anyone can register as admin**: `RegisterRequest.role` accepts `"admin"`, and the value is stored as-is. | [schemas/user.py:110](backend/app/schemas/user.py#L110), [auth.py:109](backend/app/api/v1/endpoints/auth.py#L109) |
| S2 | ✅ *Fixed in Phase 2.* 🔴 | **The order state machine can be bypassed**: `PATCH /orders/{id}` lets the buyer *or* the seller set `status` to any value. Combined with S3, a buyer can mark a delivered order as cancelled and trigger a refund. | [schemas/order.py:35](backend/app/schemas/order.py#L35), [orders.py:234-236](backend/app/api/v1/endpoints/orders.py#L234) |
| S3 | ✅ *Fixed in Phase 2.* 🔴 | Orders can be cancelled in any state except completed or cancelled, including **delivered** and **disputed**. Either party can cancel unilaterally and skip the dispute process. | [orders.py:418](backend/app/api/v1/endpoints/orders.py#L418) |
| S4 | ✅ *Fixed in Phase 2.* 🔴 | Gig moderation can be bypassed: sellers can set their own gig to `ACTIVE` via `PATCH /gigs/{id}/status` or `GigUpdate.status`, which skips `PENDING_REVIEW`. | [gigs.py:364](backend/app/api/v1/endpoints/gigs.py#L364), [schemas/marketplace.py:177](backend/app/schemas/marketplace.py#L177) |
| S5 | ✅ *Fixed: token type checked (Phase 1); 15-minute access tokens, server-side rotating refresh tokens with reuse detection and revocation (Phase 2).* *Earlier note: Revocation and rotation are still Phase 2.* 🔴 | **Refresh tokens work as access tokens**: `get_current_user` never checks `type`, so a 30-day refresh token is accepted as a bearer token. The access-token lifetime is 8 days. Tokens are not revoked on logout and refresh-token reuse is not detected. | [auth.py:60-65](backend/app/api/v1/endpoints/auth.py#L60), [config.py:25](backend/app/core/config.py#L25) |
| S6 | ✅ *Fixed in Phase 2.* 🔴 | `SECRET_KEY` defaults to a random value per process, so tokens break on every restart and are inconsistent across workers. Database credentials default to `postgres/postgres`. Both should be required settings. | [config.py:24](backend/app/core/config.py#L24) |
| S7 | ✅ *Fixed: no endpoint returns another user's email (Phase 1); only admins see emails, through `/admin/users` (Phase 2).* *Earlier note: Still to do in Phase 2: decide what `/users/{id}` should show.* 🟠 | PII exposure: `GET /users/{id}` is public and returns email, status and `last_login_at`. Order, message and gig responses embed `UserResponse`, which includes the email. Listings fall back to showing the **email** as the seller name. This enables user enumeration and lets people move deals off the platform. | [users.py:85](backend/app/api/v1/endpoints/users.py#L85), [gigs.py:258](backend/app/api/v1/endpoints/gigs.py#L258) |
| S8 | ✅ *Fixed in Phase 2.* 🟠 | No rate limiting or lockout on login, registration or messaging. The `RATE_LIMIT_*` settings exist but are not used. | `config.py` |
| S9 | ✅ *Phase 2: URLs must be https, without credentials, and can be limited to `MEDIA_ALLOWED_HOSTS`. Phase 5: uploads through the API (checked, re-encoded, metadata stripped), and our own upload URLs are accepted only from their uploader. Set `MEDIA_ALLOWED_HOSTS` before launch so outside links are refused.* 🟠 | Attachment, gallery and avatar URLs are free-form strings with no upload pipeline. That opens the door to stored-XSS links (`javascript:`), tracking pixels and phishing. | `schemas/*` |
| S10 | ✅ *Fixed in Phase 1.* 🟠 | Pagination has no upper bound (`limit=10_000_000` is accepted) on orders, messages and gig search. `MAX_LIMIT` is defined but never used. Request lists such as tags and FAQ are also unbounded. | [schemas/order.py:119](backend/app/schemas/order.py#L119), [schemas/message.py:49](backend/app/schemas/message.py#L49) |
| S11 | ✅ *Fixed in Phase 4: `next@16.5.3`, unused packages removed, `npm audit` reports 0.* 🟠 | Frontend dependencies: `npm audit` reports 27 advisories (3 critical, 16 high). This includes **`next@16.2.11` itself** (RCE advisories in image optimization). Most of the rest come from the `shadcn` CLI being listed as a *runtime* dependency. | `frontend/package.json` |
| S12 | ✅ *Fixed in Phase 1.* 🟡 | The seller's reply to a review is sent as a query parameter, so it ends up in access logs. Review edits change `rating` without recomputing the aggregates. | [reviews.py:283](backend/app/api/v1/endpoints/reviews.py#L283) |
| S13 | ✅ *Fixed in Phase 2.* 🟡 | No security headers, no trusted-host check, and `/docs` plus OpenAPI are exposed publicly. | `main.py` |

### 1.3 Business logic: orders, money and reviews

| # | Finding |
|---|---|
| M1 | 🟡 *Phase 3: everything around the provider is built and tested against a fake one (`app/infrastructure/payments/`). Connecting a real PSP is still to do.* **No payment provider.** "Escrow held" is only a database row; no money is ever captured, held or paid out. |
| M2 | ✅ *Fixed in Phase 2: an explicit `CONFIRM_PAYMENT` transition (PENDING → ACTIVE) exists for the Phase 3 webhook.* **Orders can never be delivered legitimately.** They start as `PENDING`, but delivery requires `ACTIVE`, and the only way to reach `ACTIVE` is the S2 hole. |
| M3 | ✅ *Fixed in Phase 2: `SELECT … FOR UPDATE` on every transition, an `Idempotency-Key` header on checkout, a partial unique index on open disputes. Tested with concurrent requests.* No row locking or idempotency: two concurrent `approve` calls each write a `release` transaction, and the same applies to `cancel`. |
| M4 | ✅ *Integer math and a `PLATFORM_FEE_PERCENT` setting (Phase 1); check constraints on amounts and the fee split (Phase 2).* Fee calculation uses float math (`int(price * 0.1)`) with a hard-coded 10% rate ([orders.py:51](backend/app/api/v1/endpoints/orders.py#L51)). Amounts are stored in minor units (good), but there is no `amount = fee + seller_amount` check constraint. |
| M5 | ✅ *Fixed in Phase 3 (`app/worker.py`).* No background worker: auto-release (`AUTO_RELEASE_DAYS`), late-delivery handling and `ESCROW_HOLD_DAYS` are configured but never used. |
| M6 | ✅ *Fixed: admins resolve disputes with a full refund, a release, or a partial refund (Phase 2).* Disputes can be opened but there is no admin endpoint to resolve them. The notification is created with `dispute.id = None` because it is built before the flush ([orders.py:505](backend/app/api/v1/endpoints/orders.py#L505)). |
| M7 | ✅ *Fixed in Phase 3: `ledger_accounts` and `ledger_entries` replace `transactions`; reconciliation runs daily.* The `transactions` table is not a ledger: there is no double-entry bookkeeping, no balances, no payouts or withdrawals, and no reconciliation. |
| M8 | ✅ *Fixed in Phase 1.* The rating recalculation runs before the new review is flushed (`autoflush=False`), so **the new review is left out of the average** ([reviews.py:56-83](backend/app/api/v1/endpoints/reviews.py#L56)). |
| M9 | Messaging only works inside an order, so buyers cannot ask a seller anything before purchasing. |
| M10 | ✅ *Fixed in Phase 2.* Notifications and favorites have tables but **no read endpoints**. Notifications are written but can never be fetched. |

### 1.4 Data and performance

- ✅ *(Phase 1: `JSONB` with a GIN index.)* **`tags` was `JSON`, not `JSONB`**, so `Gig.tags.contains(...)` will not work on Postgres ([gigs.py:174,201](backend/app/api/v1/endpoints/gigs.py#L174)).
- Search uses `ILIKE '%q%'` on title and description, which means full table scans. Use Postgres full-text search (a `tsvector` column with a GIN index) for the MVP.
- ✅ *(Phase 1: price sort uses a subquery; the level filter uses a subquery on profiles.)* Sorting by price joins packages and returns **duplicate gigs**. The `seller_level` filter joins `User.profile` without joining `User` first.
- ✅ *(Phase 1: one `selectinload` query.)* N+1 queries in review listings: 2 extra queries per review ([reviews.py:127-131](backend/app/api/v1/endpoints/reviews.py#L127), [users.py:236-240](backend/app/api/v1/endpoints/users.py#L236)).
- 🟡 *(Phase 1: now an atomic `UPDATE`; bot filtering is still to do.)* `view_count += 1` with a commit on every `GET /gigs/{id}`: the read path writes, the counter races under concurrency, and bots inflate it.
- ✅ *(Phase 1: returns 409 when the category has gigs.)* Deleting a category is a hard delete against an `ON DELETE RESTRICT` foreign key from gigs, so it fails with a 500 instead of a 409.
- ✅ *(Phase 1: only `/categories` remains.)* Category CRUD exists twice (`/categories` and `/gigs/categories`).
- No `CHECK` constraints (rating between 1 and 5, non-negative amounts). ✅ *(Phase 1: datetimes are timezone-aware and `get_db` rolls back on error.)*

### 1.5 Frontend

- It is the unmodified `create-next-app` page (titled "Create Next App"). It builds, and `tsc` and `eslint` pass, but there are **0 product screens**.
- 15 shadcn components are installed (base-nova style, built on `@base-ui/react`). **All 13 `@radix-ui/*` packages are unused**, and so are react-query, axios, zustand, zod, react-hook-form and date-fns (not imported yet).
- `ARCHITECTURE.md` drift: the doc says Next 15, but the project uses 16.2.11. Feature-Sliced Design is required but not set up. "Never use JavaScript" conflicts with `allowJs: true`.
- There is no typed API client or contract, despite the rule "every API endpoint must be typed".
- Auth design note: the refresh cookie is `httpOnly` and `SameSite=Lax` on the API origin. That only works if the API and the frontend share a site (for example `api.example.kz` and `example.kz`), or if the frontend proxies API calls.

### 1.6 Ops and process

- No tests (`backend/tests/` is empty), no CI, no Dockerfile or compose file, no root README, no `.env.example`.
- No structured logging, error tracking or metrics. `/health` does not check the database.
- Redis, SMTP and upload settings are defined but not used.

### 1.7 What is good (keep it)

- Sound stack choice and layering intent (`domain` / `schemas` / `api`, with `application` and `infrastructure` slots ready).
- The initial migration is well thought out: sensible foreign keys and `ON DELETE` rules, indexes on the hot columns, and uniqueness for one review per order, one package type per gig, and one favorite per user per gig.
- Money is stored as integers in minor units, with currency on every row.
- Most mutations already check ownership, and Pydantic validates most inputs.
- The refresh token is in an `httpOnly` cookie rather than `localStorage`.
- The frontend toolchain is modern and builds cleanly.

---

## 2. Roadmap

The estimates assume **one full-time developer**. Phases 2–3 (backend) and Phase 4 (frontend) can overlap once the API contract has settled at the end of Phase 1. The pilot launches in **Kyrgyzstan** (currency KGS, Russian and Kyrgyz), then other CIS countries. The legal and payment notes below are for Kyrgyzstan; every further country needs the same checks of its own.

### Phase 0: Recover and stabilize ✅ (done 2026-12-18, except the commit)

- [x] Back up every recovered file outside the repo (`../USTA1-recovery-backup/`).
- [x] Restore `domain/user.py` and `domain/marketplace.py` (from VS Code history rather than bytecode). `alembic check` reports no difference from the migration.
- [x] Restore `alembic.ini` and `env.py` (sync `psycopg2` engine, URL read from `Settings`) and the local `backend/.env`.
- [x] Fix the initial migration's downgrade so it also drops the enum types (upgrade → downgrade → upgrade now works).
- [x] Add `backend/requirements.txt` (exact pins from the current venv) and `.env.example` for both apps.
- [x] Root `README.md` covering how to run Postgres, the API and the frontend locally.
- [x] Update `ARCHITECTURE.md` to match reality (Next 16, Python 3.12, Feature-Sliced Design not set up yet).
- [x] Commit.

**Exit:** ✅ `alembic upgrade head` succeeds on an empty database, and a fresh venv built from `requirements.txt` imports the models.

### Phase 1: Make the API boot and settle the domain model ✅ (done 2026-12-18)

- [x] **Gig model decided.** Images live in a new `gig_images` table; FAQ (JSON) and requirements (text) stay on `gigs`. Migration `a1f3c5d7e9b2` moves existing gallery URLs over and can be reversed.
- [x] Every JSON column is now `JSONB`, with a GIN index on `gigs.tags`.
- [x] One schema module per area (`schemas/user.py`, `gig.py`, `order.py`, `review.py`, `message.py`, plus `common.py` for pagination). Enums are defined once, in `domain/`. `schemas/marketplace.py` is gone.
- [x] B3–B9 fixed; the duplicate `/gigs/categories` router is removed.
- [x] passlib → **pwdlib (argon2id)**, python-jose → **PyJWT**. `sub` is a string and the token `type` is checked.
- [x] `create_all` is removed from startup; only Alembic changes the schema.
- [x] Every relationship is `lazy="raise"`, with explicit `selectinload`s, and `eager_defaults` is on so timestamps never need a lazy load.
- [x] Datetimes are timezone-aware, and `get_db` rolls back on error.
- [x] Tooling: `ruff` (lint and format), `mypy --strict` with the Pydantic plugin, `pytest` with `httpx.AsyncClient` against a real PostgreSQL test database (`usta_test`, recreated each run). 14 tests, including a walkthrough that touches every router.
- [x] **CI** in `.github/workflows/ci.yml`: backend (ruff, mypy, migrations up/check/down/up, pytest) and frontend (lint, `tsc`, build).
- Also fixed along the way: S1, S5 (partly), S10, S12, M4, M8, the CORS trailing slash (B12), duplicate gigs in price sorting, N+1 review queries.

**Exit:** ✅ `uvicorn main:app` boots, `/docs` renders all 35 routes, and register → login → `/auth/me` passes in a test. CI has not run on GitHub yet; it runs on the first push.

### Phase 2: Security and the order state machine ✅ (code done 2026-12-18)

**Auth**
- [x] Only `buyer` and `seller` at registration. Admins are created with `python -m app.cli create-admin`.
- [x] Email verification and password reset with single-use tokens, stored as SHA-256 hashes, with an expiry. Resending invalidates the previous link. Answers never reveal whether an email is registered.
- [x] 15-minute access tokens with a checked `type` claim. Opaque refresh tokens stored server-side (`refresh_tokens`), rotated on every use; replaying a rotated token revokes the whole session family. Logout, password change and password reset revoke sessions.
- [x] `ENVIRONMENT=staging|production` refuses to start with a weak `SECRET_KEY`, the default database password, `ALLOWED_HOSTS=*`, the in-memory rate limiter, or no SMTP server.
- [x] Rate limits on login, registration, password reset, refresh, order creation, messages and reviews. Memory backend locally, Redis in production (both tested in CI).
- [ ] **Connect a transactional email provider** (SMTP credentials in production). Until then, emails are written to the API log.

**Authorization and correctness**
- [x] `PATCH /orders/{id}` only edits requirements. Every status change goes through one transition table (`app/application/orders.py`) under `SELECT … FOR UPDATE`; checkout accepts an `Idempotency-Key`.
- [x] Cancellation rules per state: the buyer before payment or after a missed deadline, the seller until delivery, then only through a dispute. Only admins resolve disputes.
- [x] Gig moderation: sellers submit, withdraw, pause and resume; only admins approve or reject (with a reason). Editing what buyers see on a published gig sends it back to review. Owners and admins can preview unpublished gigs.
- [x] Public and private user schemas; emails only for the user themself and admins.
- [x] `limit` capped, list fields and tags bounded, media URLs validated (https only, no credentials, optional host allow-list).
- [x] Admin endpoints: moderation queue, approve and reject; disputes (refund, release, partial refund); user search, suspension (ends sessions, pauses gigs) and reactivation.
- [x] Notifications (list, unread count, mark read) and favorites endpoints.
- [x] Review aggregates and the JSON reply body (Phase 1).
- [x] Security headers (CSP, nosniff, frame denial, HSTS when deployed), `TrustedHostMiddleware`, and `/docs` off by default when deployed. Check constraints on amounts, ratings and revisions.

**Tests (definition of done)**
- [x] An **authorization matrix**: every route is classified as public or lists who must be refused, and a test fails when a new route is not classified.
- [x] The **state-machine table**: every (state × action × actor) combination, plus concurrent approve/approve and approve/dispute, and racing idempotent checkouts.
- [ ] **Review the OWASP ASVS Level 1 checklist** with a human before launch. A self-check by area is done, with the open points marked ([docs/SECURITY-CHECKLIST.md](docs/SECURITY-CHECKLIST.md)); an independent review is still needed.

**Exit:** ✅ the authorization matrix and state-machine suites are green. Outstanding: an email provider and the ASVS review.

### Phase 3: Payments and escrow ✅ code done 2026-12-18 (real provider still to connect)

- [ ] **Pick a payment provider (PSP) that works in Kyrgyzstan, supports KGS and the ways people there pay (local cards, Visa/Mastercard, QR payments from bank apps), and can do marketplace or split payouts.** Avoid holding customer funds yourself; holding third-party money can require a license. **Check this with a lawyer before you build.** *This is your decision. To connect it, implement `PaymentProvider` (`backend/app/infrastructure/payments/base.py`: checkout, webhook verification, refund, payout) and register it in `get_payment_provider`. Sellers will also need payout details (card or IBAN), which depends on the provider.*
- [x] Checkout flow: orders are created as `pending_payment`; `POST /orders/{id}/checkout` opens (or resumes) a provider checkout; the order becomes `active` **only from a verified webhook**. Signatures and timestamps are checked, events are stored once (`payment_events`), a payment for the wrong amount never activates an order, and money that arrives for an expired order is refunded automatically.
- [x] A double-entry **ledger** (`ledger_accounts`, `ledger_entries`): escrow, platform revenue, seller balances, pending refunds and payouts. Every journal must sum to zero. Full and partial refunds, payouts after `ESCROW_HOLD_DAYS`, integer math only, fee rate in config.
- [x] Background worker (`python -m app.worker`, no extra infrastructure: PostgreSQL advisory locks keep each job single-instance): expire unpaid orders, auto-complete after `AUTO_RELEASE_DAYS`, late-delivery notices, send refunds and payouts with retries, and a daily reconciliation that alerts admins. Admins can list failed refunds and retry them.
- [ ] Reconciliation **against the provider's settlement reports**: needs a real provider (a TODO in `reconcile_books`).
- [ ] Legal pages (terms, privacy, refunds): drafts are on the site in all three languages, marked as not reviewed (`frontend/src/views/info/content/`). **A lawyer must approve them. Also check Kyrgyzstan's personal-data law with a local lawyer**: whether the platform must register as a personal-data holder, and whether users' data may be stored or processed outside the country. The answer decides where the database is hosted (Phase 5). Also check how sellers' income is taxed and what that means for payouts.

**Exit:** ✅ in test mode, pay → deliver → approve → payout and pay → dispute → partial refund both run end to end, and the ledger reconciles to zero (`backend/tests/test_payments.py`). Outstanding: the real provider and the legal pages.

### Phase 4: Frontend MVP ✅ done 2026-12-23 (staging run still to do)

**Foundation**
- [x] `next@16.5.3`, `shadcn` moved to devDependencies, unused `@radix-ui/*`, axios and zustand removed, `allowJs: false`, Node 22. `npm audit`: 0 advisories.
- [x] Feature-Sliced Design (`app`, `views` (FSD "pages": Next reserves `src/pages`), `widgets`, `features`, `entities`, `shared`), with the layer boundaries enforced by ESLint.
- [x] A typed API client generated from FastAPI's OpenAPI (`openapi-typescript` + `openapi-fetch`). CI fails if `frontend/openapi.json` or the generated types drift from the backend.
- [x] Auth: sign-up, email confirmation, sign-in, password reset and change, token refresh, route guards. The browser calls the API through a same-origin `/api/v1` rewrite, so the HttpOnly refresh cookie is first-party; the access token lives in memory only, and refreshes are serialized across tabs (Web Locks) so token rotation never trips reuse detection.
- [x] i18n: Russian, Kyrgyz and English under `/ru`, `/ky`, `/en`, chosen from the last visit or the browser; prices in som (KGS), shown as "3 000 сом" because most fonts lack the new ⃀ sign. *The Kyrgyz text needs a native speaker's review.* (Kazakh was dropped for the pilot; it is in git history for the Kazakhstan launch.)
- [x] Everything the API says is translated: category names, notifications, emails and error messages. Tests fail when a new message has no translation.

**Screens**
1. [x] Home, categories, search with filters (server-rendered, shareable URLs).
2. [x] Gig page with packages, reviews, seller, favorites; unpublished gigs previewable by their seller and admins.
3. [x] Checkout and return: order → provider checkout (fake provider page for now) → order page that waits for the webhook.
4. [x] Order page: status, payment, deliver, revision, accept, cancel, dispute, chat (polling), review.
5. [x] Seller: create and edit gigs with image upload, see why a gig was sent back, my gigs with submit/pause/resume, earnings and payouts.
6. [x] Buyer: orders, favorites. Notifications for everyone, with an unread badge.
7. [x] Admin: overview, reports, categories, audit log, error log, moderation queue, disputes (refund, release, partial refund), users (suspend, reactivate), finance (books reconciliation, failed refund retries).

**Quality**
- [x] Unit tests (Vitest): money, search filters, order actions, redirects, errors, and dictionary completeness for every language.
- [x] Playwright browser tests in CI against the real API, a fresh database and the production build: search → sign-up → buy → pay → deliver → chat → accept → review → earnings → new gig → moderation → books balance, and pay → dispute → partial refund.
- [x] Metadata per page, canonical and language alternates, Open Graph for gig pages, live sitemap, robots.txt (indexing only when `ALLOW_INDEXING=true`).
- [x] Accessibility: the browser tests run axe (WCAG 2.2 A and AA plus best practices) on every screen, in every language and on a phone viewport; nothing is exempted. Fixed on the way: contrast, unnamed controls, heading order, label/text mismatches.
- [x] Lighthouse budget in CI for the public pages (median of 3 runs): performance ≥ 80, accessibility, best practices and SEO ≥ 95, LCP ≤ 2.5 s, CLS ≤ 0.1, TBT ≤ 300 ms. Locally they score 89–100 on performance and 100 on the rest.
- [x] Content-Security-Policy with a fresh nonce per page (`frontend/src/shared/lib/csp.ts`): no inline or third-party scripts, no framing. The browser tests fail on any CSP violation and check that injected markup cannot run script. Violations are reported to Admin > Errors.
- [x] Found by the browser tests: behind the web app's `/api/v1` proxy, the API saw one address for all users, so everyone shared one rate-limit bucket. The API now trusts `X-Forwarded-For` only from `TRUSTED_PROXIES`.

**Exit:** ✅ the end-to-end happy path, the accessibility audit and the Lighthouse budget pass in CI. Outstanding: a native speaker's review of the Kyrgyz text.

### Phase 5: Production infrastructure ✅ code done 2026-12-24 (hosting, staging and production still to do)

Everything that does not depend on the hosting choice is done; [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) is the runbook.

- [x] Dockerfiles for the API (also the worker and migrations) and the site (Next.js standalone), non-root, release tag baked in. `docker-compose.yml` runs the whole stack locally (Postgres, Redis, Mailpit, migrations, API, worker, site), and CI runs the browser tests and Lighthouse against exactly those images.
- [x] Observability: JSON logs with request IDs (taken from the proxy or generated, returned in `X-Request-ID`), one line per request with route template and duration, no query strings or bodies. `/health` (liveness, release) and `/ready` (database and Redis). Sentry for the API and the worker, with personal data kept out (tested).
- [x] Image upload: the API checks, re-encodes and strips images (GPS positions in phone photos included) and stores them locally or in any S3-compatible bucket. Uploads go through the API instead of presigned URLs, so nothing unchecked is ever served. The worker deletes unused uploads.
- [x] Dependency scanning: `pip-audit` and `npm audit` fail CI; Dependabot for pip, npm, Docker and Actions.
- [x] Load test (`backend/scripts/loadtest.py`, also a short run in CI). It found and fixed: password hashing blocking the event loop, search reading every gig (trigram indexes), and page views reshuffling sellers' gig lists. Four API processes serve 50 simulated users within target (search p95 60 ms, checkout 324 ms); details in the runbook.
- [x] Database pool configurable per process; Redis password and TLS for managed Redis.
- [x] Backups: `ops/backup.sh`, and `ops/restore-drill.sh`, which restores into a scratch database, migrates it, checks the books and cleans up (rehearsed on a test database, failure cases included).
- [x] Release, rollback (previous image, never `alembic downgrade`; expand/contract migrations) and client-address rules documented.
- [ ] **Hosting** (owner's decision): managed Postgres with point-in-time recovery, Redis, object storage with a CDN or one server with a volume, email, Sentry account. Check data-residency rules first (Phase 3).
  - 2026-12-25: the **test pilot runs free on Vercel** with a Neon database and Vercel Blob for images: <https://usta-kg.vercel.app> ([docs/VERCEL.md](docs/VERCEL.md)). The free plan forbids commercial use, so real payments need Vercel Pro or another host. (PythonAnywhere, prepared the day before, was dropped.)
- [x] Staging: the Vercel pilot, with secrets in Vercel and migrations run by its build.
- [ ] Production environment on a paid plan, once there is a payment provider.
- [x] An hourly uptime check from GitHub Actions that emails the owner; admins are notified when the books do not balance; errors and late jobs show in the admin area.
- [ ] Alerts on 5xx rate and latency (needs the paid host or Sentry).
- [x] Browser errors, server rendering errors and CSP violations under Admin > Errors; queue depth, failed payment events and job runs under Admin > Overview.

**Exit:** staging matches production. A backup restore and a rollback have each been performed once **on the real hosting** (rollback: done on Vercel 2026-12-25; restore: the drill script is ready).

### Phase 6: Launch readiness (1–2 weeks)

- [ ] A private beta with a few real sellers and buyers on real (small) payments.
- [x] Runbooks for payment incidents, stuck orders, disputes, reports and data deletion requests ([docs/RUNBOOKS.md](docs/RUNBOOKS.md)), with a command that erases an account.
- [x] Trust and safety: report buttons, contact details hidden in messages, admin audit log.
- [ ] Support channel: the help page is ready; set `SUPPORT_CONTACT` (owner). Pilot numbers are in Admin > Overview, without tracking. No status page yet.
- [ ] Final security review: re-run the authorization matrix, an external pen test if budget allows, and secret rotation.
- [x] Login limits per account for failed passwords, with a looser per-address limit: mobile carriers put many customers behind one address (carrier NAT).
- [ ] Before real money: a second sign-in factor for admins, and refusing passwords from known leaks.
- [ ] Rerun the load test on the production servers and set `WEB_CONCURRENCY` and the pool sizes from it.

**Go-live checklist:** zero open 🔴 findings · CI green · backups verified · on-call alerts reach a human · legal pages live · PSP in live mode.

### After launch

- Real-time messaging (WebSockets) and pre-order inquiries (M9).
- Better search (Meilisearch or OpenSearch) once Postgres trigram search stops being enough. Past about 20,000 gigs, store each gig's lowest price on the gig for the price sort.
- Seller levels and response-time metrics, computed by scheduled jobs.
- Promotions, coupons, seller analytics, a mobile-friendly PWA.
- More CIS countries: at first one deployment per country (its `CURRENCY`, languages, payment provider and legal pages); shared accounts and multi-currency payouts only once there is demand.

---

## 3. Suggested first week

| Day | Work |
|---|---|
| 1 | ✅ Phase 0: files recovered, Alembic restored, `requirements.txt`, `.env.example`, README |
| 2 | ✅ Gig model decided, migration `0002`, schema modules and enums merged |
| 3 | ✅ Syntax and import errors fixed, pwdlib and PyJWT, the app boots |
| 4 | ✅ pytest with a test database, auth and walkthrough tests, CI for both apps |
| 5 | ✅ Phase 2: S1–S8 and S13 closed, state machine, moderation, admin tools |
