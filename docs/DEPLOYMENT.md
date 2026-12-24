# Deploying Usta

How the pieces fit, what to set, how to release and roll back, and how to check that backups
work. Hosting is not chosen yet (see "Before the first deploy"), so commands are written for
plain Docker; translate them to whatever the host provides.

For the low-cost pilot on PythonAnywhere (no Docker, no Redis, no point-in-time recovery) see
[PYTHONANYWHERE.md](PYTHONANYWHERE.md).

## What runs

```
visitor ──https──▶ load balancer (TLS) ──▶ web  (Next.js, usta-web image, :3000)
                                             │  /api/v1/* forwarded on the private network
                                             ▼
                                            api  (FastAPI, usta-api image, :8000) ──▶ PostgreSQL 16
                                             │                                   └──▶ Redis 7
                                            worker (same image, python -m app.worker)
                                             └──▶ SMTP, payment provider, media storage
```

- **web** serves every page and forwards `/api/v1/*` to the API (`frontend/src/proxy.ts`), so
  the browser only ever talks to one origin and the refresh cookie is first-party. It is
  stateless: run two or more behind the load balancer.
- **api** runs `WEB_CONCURRENCY` processes (one per CPU core). Stateless apart from uploaded
  files when `MEDIA_STORAGE=local`.
- **worker** runs the scheduled jobs: unpaid order expiry, auto-completion, late-order notices,
  refunds, payouts, daily books reconciliation, deleting unused uploads. Run one or more: each
  job takes a Postgres advisory lock, so two workers never run the same job at once.
- **migrate** is the API image running `alembic upgrade head`, once per release, before the new
  code starts.

`docker-compose.yml` wires all of this together locally (with Mailpit instead of real email and
the fake payment provider); see "Running the stack locally".

## Before the first deploy

Accounts and decisions that only the owner can make. Each is a TODO until done:

- [ ] **Hosting** for the containers, Postgres and Redis. If personal data must stay in
      Kyrgyzstan (ask the lawyer, Phase 3), that rules out most foreign clouds; local hosts
      often have no managed Postgres or S3, see "Media storage" and "Backups".
- [ ] **Managed PostgreSQL 16** with daily backups and point-in-time recovery, UTF-8 locale
      (not `C`: search needs it for Cyrillic), and the `pg_trgm` extension available.
- [ ] **Redis 7** (rate limits). No persistence needed.
- [ ] **Object storage** with a CDN in front (or a shared volume, see "Media storage").
- [ ] **Email**: an SMTP provider and a sending domain with SPF, DKIM and DMARC.
- [ ] **Sentry** project (errors). Free tier is enough for the pilot.
- [ ] **Payment provider** for KGS, with webhook signing. `PAYMENT_PROVIDER=fake` is refused in
      production, so this blocks launch.
- [ ] **Domain and TLS** (`usta.kg` is used as the example below).
- [ ] A **secret store** (the host's, or at least a password manager): nothing secret goes in the
      repository or in images.

## Configuration

Every variable is described in `backend/.env.example` and `frontend/.env.example`. In staging
and production (`ENVIRONMENT=staging|production`) the API **refuses to start** with a weak
`SECRET_KEY`, the default database password, `ALLOWED_HOSTS=*`, the in-memory rate limiter, no
`SMTP_HOST`, a short `PAYMENT_WEBHOOK_SECRET`, media served over http, or (in production) the
fake payment provider. A refusal lists every problem at once.

API and worker (one environment for both):

| Variable | Production value |
|---|---|
| `ENVIRONMENT` | `production` (or `staging`) |
| `RELEASE` | set at build time from the git SHA (`--build-arg RELEASE=...`); shown in `/health`, logs and Sentry |
| `SECRET_KEY`, `PAYMENT_WEBHOOK_SECRET` | 48 random bytes each, from the secret store |
| `POSTGRES_SERVER`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | the managed database |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | 5 and 10 by default, per process: see "Database" |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, `REDIS_TLS`, `RATE_LIMIT_BACKEND=redis` | the managed Redis (`REDIS_TLS=true` for `rediss://`) |
| `ALLOWED_HOSTS` | `usta.kg,www.usta.kg` plus the API's private host name |
| `FRONTEND_URL` | `https://usta.kg` (links in emails, the payment provider's return address) |
| `TRUSTED_PROXIES` | the private network of the web servers and load balancer: see "Client addresses" |
| `SMTP_*`, `EMAILS_FROM_EMAIL` | the email provider |
| `MEDIA_STORAGE`, `MEDIA_PUBLIC_URL`, `S3_*` | see "Media storage" |
| `SENTRY_DSN`, `SENTRY_TRACES_SAMPLE_RATE` | the Sentry project; 0.1 is plenty |
| `LOG_LEVEL` | `INFO`; logs are JSON lines when deployed |
| `WEB_CONCURRENCY` | API only: the number of CPU cores |

Web:

| Variable | Production value |
|---|---|
| `API_URL` | the API on the private network, e.g. `http://api:8000` |
| `SITE_URL` | `https://usta.kg` |
| `ALLOW_INDEXING` | `true` in production only |

All web settings are read at start-up, so **one image serves staging and production**. Do not add
`NEXT_PUBLIC_*` variables: those are frozen into the build.

## Releasing

CI (`.github/workflows/ci.yml`) must be green on the commit: lint, types, unit and API tests,
migrations up/down/check, dependency audits, then the browser tests and Lighthouse against the
real images. Then:

```bash
SHA=$(git rev-parse --short HEAD)
docker build -t REGISTRY/usta-api:$SHA --build-arg RELEASE=$SHA backend
docker build -t REGISTRY/usta-web:$SHA frontend
docker push REGISTRY/usta-api:$SHA && docker push REGISTRY/usta-web:$SHA

# 1. Migrate, once, with the new image, while the old code still serves traffic.
docker run --rm --env-file api.env REGISTRY/usta-api:$SHA alembic upgrade head

# 2. Roll out api and worker, then web (the host's rolling update; one instance at a time).
# 3. Check:
curl -sf http://API_HOST:8000/ready                    # database and Redis reachable
curl -sf http://API_HOST:8000/health | grep "$SHA"      # the new release is the one answering
curl -sfI https://usta.kg/ru | head -1                  # the site, through the load balancer
```

Then sign in, open a gig and an order, and watch Sentry and the error rate in the logs for
fifteen minutes. Build images in CI or on a clean checkout, never from a working copy with
uncommitted changes.

### Migrations and rollback

Old and new code run side by side during a rollout, and a rollback runs the old code against
the new schema. So every migration must work with **both** the code before it and after it
("expand, then contract"):

- Adding a table, a nullable column, a column with a default, or an index: safe in one release.
- Renaming or removing a column, or making it NOT NULL: in two releases. First add the new
  column and write to both (or stop reading the old one); remove the old column in a later
  release, once nothing reads it.
- On a large table, create indexes `CONCURRENTLY` by hand before the release; migrations use
  `IF NOT EXISTS` where that matters (see `0ac9d3cd4e71`).

**Rolling back** means deploying the previous image tag; the schema stays where it is. Do not run
`alembic downgrade` in production: downgrades drop columns and tables, and the data with them.
If a migration itself is wrong, fix it forward with a new migration. Write down the previous
tag before each release so a rollback is one command.

## Client addresses

Rate limits (login, sign-up, uploads, ...) are per visitor address, so the API must see the real
one. The API takes it from `X-Forwarded-For`, but only when the request comes from an address in
`TRUSTED_PROXIES`; from anywhere else the header is ignored.

- The load balancer must **append** the visitor's address to `X-Forwarded-For` (most do by
  default). The web app passes the header on unchanged.
- `TRUSTED_PROXIES` lists exactly the private network of the web servers (and the load balancer,
  if it also routes `/api/v1` straight to the API). Too narrow, and every visitor shares the web
  server's address and one rate-limit bucket. Too wide, and visitors can pick their own address.
- **The web servers and the API must not be reachable from the internet**, only through the load
  balancer. A visitor who reached the web app directly could send any `X-Forwarded-For` and have
  it passed on and trusted.

Known limit for Phase 6: mobile carriers in Kyrgyzstan put many customers behind one address
(carrier NAT), and the login limit (10 tries per 5 minutes) counts per address only, so at busy
times unrelated people on one carrier address could lock each other out. Watch for 429s on
`/auth/login` during the beta. The fix is a per-account limit for failed passwords, with a
looser per-address one.

## Health checks, logs and errors

- `GET /health` (API, port 8000, not through the site): liveness, release, never touches the
  database. Use for container restarts.
- `GET /ready`: checks the database and Redis (3 s each), 503 if either fails. Use for the load
  balancer's or orchestrator's readiness check, so an API that lost its database gets no traffic.
- The web container answers on `/ru` (a server-rendered page that calls the API).
- **Logs** are one JSON object per line on stdout (`LOG_FORMAT=json` is automatic when deployed):
  time, level, logger, message, `request_id`, and for each request method, path, route template,
  status and duration. Query strings and bodies are never logged. `X-Request-ID` is accepted from
  the proxy or generated, returned in the response, and attached to Sentry events, so a user's
  report, a log line and an error can be matched up.
- **Sentry** gets unhandled errors from the API and the worker, tagged with the release and
  request id. Cookies, headers other than user agent, content type and request id, bodies, query
  strings, user details and local variables are never sent (`backend/app/core/sentry.py`, tested).
- **Alert on** (in the host's monitoring or a log-based alert): `/ready` failing, 5xx above 1% for
  5 minutes, p95 latency above 1 s, any `app.worker` ERROR, and the daily `reconcile_books`
  reporting problems (the books do not balance: stop payouts and investigate). An uptime check on
  `https://usta.kg/ru` from outside the host.

Still to do: frontend errors in Sentry (`frontend/src/instrumentation.ts` only logs server
errors), CSP violation reports, and metrics beyond logs (queue depth, webhook failures).

## Database

- **Connections.** Each process has its own pool: `DB_POOL_SIZE` (kept open) plus
  `DB_MAX_OVERFLOW` (opened under load), 5 + 10 by default. Keep
  `(API processes + worker processes) x (pool + overflow)` below Postgres's `max_connections`
  (often 100 on small managed plans), with about 10 left for migrations and `psql`. Four API
  processes and a worker use at most 75.
- **No PgBouncer in transaction mode**: the worker's advisory locks and asyncpg's prepared
  statements need session-level connections. Connect directly, or use session mode.
- **Search** uses trigram indexes (`pg_trgm`, created by migration `0ac9d3cd4e71`; it is a trusted
  extension, so the database owner can create it). They only help Cyrillic text if the database
  locale is UTF-8 (`en_US.UTF-8` or `C.UTF-8`); with the `C` locale search still works, but reads
  every gig. The API sets `random_page_cost=1.1` on its own connections (SSD storage), without
  which Postgres scans every gig for common words.
- **Statement timeouts**: consider `ALTER ROLE usta SET statement_timeout = '15s'` so one runaway
  query cannot hold connections forever.

## Backups

Two layers:

1. **The host's backups** with point-in-time recovery (7+ days). This is the main safety net for
   "restore to five minutes before the mistake".
2. **Our own dumps**, which we control, can move off the provider, and actually test:

```bash
# Nightly, from a machine that can reach the database (PG* are libpq's variables):
PGHOST=... PGUSER=... PGPASSWORD=... PGDATABASE=usta ops/backup.sh /srv/backups
# -> /srv/backups/usta-20261224T010000Z.dump and .sha256, readable by that user only
```

Copy the dumps to storage in a different place from the database, encrypted, and delete old ones
on the schedule the privacy policy promises (for example: 14 daily, 8 weekly).

**Restore drill**, at least once before launch and then monthly:

```bash
ops/restore-drill.sh /srv/backups/usta-20261224T010000Z.dump
```

It checks the checksum, restores into a new database `usta_restore_drill_<time>` on the same
server, migrates the copy to the checked-out release if it is behind (rehearsing the next
deploy's migrations on real data), runs `python -m app.cli check-books` (the ledger must balance
and agree with orders, refunds and payouts), prints row counts and the time taken, and drops the
copy (`--keep` keeps it). It fails loudly on a damaged file or a failed restore and still cleans
up; both cases are tested. Write the date and the time taken in the operations log: the time is
your real recovery time.

A real restore: stop the worker (so no payouts are sent from stale data), restore into a new
database the same way, check it, point `POSTGRES_DB` at it, start the API and worker, then
reconcile payments with the provider's dashboard for the window between the backup and the
incident.

## Media storage

Uploaded images (gig pictures, avatars, chat and delivery attachments) are decoded and re-encoded
by the API (metadata, including phone GPS positions, removed), and stored under random names.

- `MEDIA_STORAGE=s3` (recommended): any S3-compatible service. Set `S3_BUCKET`,
  `S3_ENDPOINT_URL` (for non-AWS), `S3_REGION`, credentials through `AWS_ACCESS_KEY_ID` and
  `AWS_SECRET_ACCESS_KEY` (or the host's machine role), and `MEDIA_PUBLIC_URL` to the CDN or
  public bucket address (https). Files never change, so cache them forever at the CDN.
- `MEDIA_STORAGE=local`: files in `MEDIA_DIR` (`/app/media` in the image), served by the API at
  `/api/v1/media/...` through the site. Every API and worker container must mount **the same
  volume**, which in practice means one server. Back the volume up with the database. Fine for a
  small pilot on a host without object storage; move to S3 before running several API servers.

Uploads go through the API, not straight to the bucket with presigned URLs, so that every image
is checked and stripped before anyone can see it, and so no bucket CORS rules or extra CSP origins
are needed. Images are at most 10 MB (`UPLOAD_MAX_BYTES`; the site's proxy buffers up to 11 MB,
set in `frontend/next.config.ts`: raise both together). The worker deletes uploads nothing refers
to, a day after upload.

## Capacity

`backend/scripts/loadtest.py` simulates people who search (60%), open gigs (30%) and buy with the
fake provider (10%), a second or so apart, against 5,000 gigs. Targets (95th percentile): search
and gig page 300 ms, a whole checkout (four requests) 1 s. Measured on an 8-thread laptop that
also ran Postgres and the load generator (2026-12-24):

| API processes | Simulated people | Search p95 | Gig page p95 | Checkout p95 |
|---|---|---|---|---|
| 1 | 50 | 510 ms ✘ | 567 ms ✘ | 1,614 ms ✘ |
| 4 | 50 | 60 ms ✓ | 46 ms ✓ | 324 ms ✓ |
| 4 | 100 | 363 ms ✘ | 396 ms ✘ | 1,192 ms ✘ |

One API process handles about 65 requests a second. Postgres stayed nearly idle, so capacity
grows with API processes and CPU cores. Fifty simulated people pausing one second are roughly
the load of several hundred real visitors, who read for much longer between clicks: a 4-core API
server is ample for the pilot. Rerun before launch on the real servers:

```bash
cd backend
POSTGRES_DB=usta_load venv/bin/alembic upgrade head           # a throwaway *_load database
POSTGRES_DB=usta_load venv/bin/python -m scripts.loadtest seed --gigs 5000
POSTGRES_DB=usta_load RATE_LIMIT_ENABLED=false WEB_CONCURRENCY=4 venv/bin/uvicorn main:app --port 8030
venv/bin/python -m scripts.loadtest run --base-url http://localhost:8030 --users 50 --duration 60
```

Never point it at production: it creates orders and payments.

When the catalogue passes about 20,000 gigs, sorting search results by price (a subquery per gig)
will need the lowest price stored on the gig.

## Running the stack locally

```bash
docker compose up --build        # Docker Compose v2 ("docker compose", not "docker-compose" 1.x)
# site http://localhost:3000, API http://localhost:8000/docs, email http://localhost:8025
docker compose run --rm -e DEMO_PASSWORD=choose-one api python -m app.cli seed-demo
```

`docker-compose` 1.x cannot read this file (it rejects the project `name:` and fails recreating
containers); install the Compose v2 plugin. CI builds and runs exactly this stack for its browser
tests.

## Security headers and policies

- The site sends a Content-Security-Policy with a per-request nonce (`frontend/src/shared/lib/csp.ts`).
  `form-action 'self'` may need the payment provider's checkout origin if its flow posts a form
  from our pages; add that origin when integrating the provider, and run the browser tests.
- HSTS: turn it on at the load balancer once https works on every host name
  (`max-age=31536000; includeSubDomains`), not before.
