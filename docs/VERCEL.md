# The pilot on Vercel

The site and the API run as one Vercel project, `usta-kg`, at <https://usta-kg.vercel.app>, on
free plans, in Frankfurt.

> **Only for testing without real money.** Vercel's free (Hobby) plan allows personal,
> non-commercial use only. Before the first real payment, move the project to Vercel Pro
> (20 US dollars per user a month) or run the Docker images somewhere else
> ([DEPLOYMENT.md](DEPLOYMENT.md)).

## What runs where

| Part | Where | Free plan's limits (December 2026) |
|---|---|---|
| Site and API | Vercel "services" (beta), described in [`vercel.json`](../vercel.json) | a month: 100 GB of traffic, 1 million requests, 4 hours of processor time |
| Database | Neon `usta-db`, PostgreSQL 18 | 1 GB, 100 compute hours a month, sleeps after 5 idle minutes, can go back 6 hours |
| Uploaded images | Vercel Blob `usta-photos` | see the Storage tab |
| Background jobs | inside the API: after a visit, at most every 2 minutes, and once an hour by `schedules` in `vercel.json` | |
| Login limits | in the database (`RATE_LIMIT_BACKEND=postgres`), so no Redis | |

Past a limit, Vercel pauses the project until the month ends. Check **Usage** in the Vercel
dashboard once a week during the pilot. The first visit after a quiet spell takes a few seconds
while the database wakes up.

The pilot runs with `ENVIRONMENT=staging`: the test payment provider is allowed, search engines
are kept out, and emails are off, so new accounts work without confirmation.

## Everyday work

Once: `npm i -g vercel`, `vercel login`, and `vercel link` in the repository (project `usta-kg`).

**Release** the current folder, after CI is green on `main`:

```bash
vercel deploy --prod
```

The build runs the migrations and adds missing starter categories
(`backend/scripts/vercel-build.sh`) before the new version goes live, so a migration must also
work with the version that is still running. To release on every push to `main` instead, connect
the repository under Settings > Git (this needs Vercel's app on the GitHub account).

**Go back** to the previous version (the second address in the list; tried on 2026-12-25, it takes a
few seconds). The database stays as it is. The free plan can only go back one version:

```bash
vercel ls usta-kg --prod
vercel rollback https://usta-…vercel.app
```

After a rollback Vercel no longer switches to new releases by itself: follow the next
`vercel deploy --prod` with `vercel promote <its address>`.

**Administration commands** (`backend/app/cli.py`) run on your computer against the live database:

```bash
backend/scripts/on-vercel.sh create-admin you@example.com --name "Your name"
backend/scripts/on-vercel.sh reset-link user@example.com --lang ky
backend/scripts/on-vercel.sh check-books
backend/scripts/on-vercel.sh erase-user user@example.com
```

**Logs**: `vercel logs --since 1h` (kept for one hour). Errors stay for a month under Admin >
Errors.

**Is it up?** `.github/workflows/uptime.yml` asks `/ready` and the home page every hour and GitHub
emails the repository's owner when that fails.

## Settings

`vercel env ls production` lists the names; secrets cannot be read back, only replaced. Changes
apply from the next release. Everything is described in `backend/.env.example` and
`frontend/.env.example`.

| Name | Value |
|---|---|
| `ENVIRONMENT` | `staging` |
| `SECRET_KEY`, `PAYMENT_WEBHOOK_SECRET`, `CRON_SECRET` | random, made with `openssl rand -hex 32` |
| `FRONTEND_URL`, `SITE_URL`, `BACKEND_CORS_ORIGINS` | the public address |
| `ALLOWED_HOSTS` | the public host name, and `*.services.vercel-infra.com`: the name under which the site calls the API inside Vercel. The address of each release, which the hourly schedule calls, is added by itself |
| `RATE_LIMIT_BACKEND` | `postgres` |
| `MEDIA_STORAGE`, `MEDIA_PUBLIC_URL` | `vercel_blob` and the store's public address |
| `UPLOAD_MAX_BYTES` | `4000000`: Vercel refuses requests above 4.5 MB (the browser scales photos down first) |
| `REQUIRE_EMAIL_VERIFICATION` | `false` until there is an email provider |
| `JOBS_ON_TRAFFIC_SECONDS` | `120` |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `2` and `3`: Vercel may run several copies of the API |
| `SUPPORT_CONTACT` | not set yet: an email, a link or a phone number for the help page |
| `DATABASE_URL_UNPOOLED`, `BLOB_READ_WRITE_TOKEN` and others | set by Neon and Blob |

For example, to publish a support contact:

```bash
vercel env add SUPPORT_CONTACT production
```

A new address (own domain): add it under Settings > Domains, then change `FRONTEND_URL`,
`SITE_URL`, `BACKEND_CORS_ORIGINS` and `ALLOWED_HOSTS`, and release.

**Emails later:** set the `SMTP_*` variables and `REQUIRE_EMAIL_VERIFICATION=true`. Accounts made
before that keep working only if confirmed: people get the link from the sign-in page.

## Backups

Neon can go back 6 hours on the free plan (Restore in its dashboard). That does not cover a
mistake found the next day, so take a copy before each release and once a week. It contains
personal data: keep it encrypted and never in this public repository.

```bash
vercel env run -e production -- sh -c 'docker run --rm -e PGHOST="$PGHOST_UNPOOLED" -e PGUSER -e PGPASSWORD -e PGDATABASE -e PGSSLMODE=require postgres:18 pg_dump --format=custom --no-owner' > usta-$(date +%F).dump
```

`ops/restore-drill.sh` checks such a file (it needs PostgreSQL 18's tools for this database). This has
been rehearsed on a local database, not yet with a copy of the live one.
