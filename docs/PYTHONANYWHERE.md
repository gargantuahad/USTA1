# Running the pilot on PythonAnywhere

A low-cost way to put Usta online for the Kyrgyzstan pilot. All of it runs on PythonAnywhere's EU
site (eu.pythonanywhere.com): the API, the website, the background jobs, PostgreSQL and the
uploaded photos. The code comes from GitHub. For the full production setup (Docker, managed
database, Redis, object storage) see [DEPLOYMENT.md](DEPLOYMENT.md). This guide only covers what
is different here.

| Part | Where on PythonAnywhere | Started by |
|---|---|---|
| API (FastAPI) | website `api.example.kg`, on a unix socket | `ops/pythonanywhere/api.sh` |
| Website (Next.js) | website `www.example.kg`, on a unix socket | `ops/pythonanywhere/web.sh` |
| Background jobs | always-on task | `ops/pythonanywhere/worker.sh` |
| Database backups | hourly scheduled task | `ops/pythonanywhere/backup.sh` |
| PostgreSQL | the account's Postgres server | — |
| Uploaded photos | the account's disk, served by the API | — |

`example.kg` stands for your domain and `USERNAME` for your PythonAnywhere user name.

## What you give up compared with DEPLOYMENT.md

- **No point-in-time recovery.** PythonAnywhere keeps Postgres safe from hardware failure but
  cannot roll it back to a moment. After a bad migration or a deleted table you restore the last
  hourly dump, so up to an hour of data is lost.
- **ASGI websites are beta.** PythonAnywhere runs the API and the website through its
  "ASGI (beta)" system and warns that the commands may still change.
- **No Redis.** The API runs as one process and keeps rate-limit counters in memory
  (`RATE_LIMIT_BACKEND=memory`, `WEB_CONCURRENCY=1`). The counters reset when the API restarts.
- **The website on PythonAnywhere is untested.** Its docs say any server that listens on a unix
  socket can run as a website, and `frontend/socket-server.mjs` does that (tested locally). If
  it does not work there, host the website on Vercel and keep the API and database here: set the
  website's `API_URL` to `https://api.example.kg`.
- **Capacity.** One API process is enough for a pilot with a few hundred users. Before a wider
  launch, run the load test (`backend/scripts/loadtest.py`) against the site.

## 1. Account and domain (you do this)

1. Sign up at https://eu.pythonanywhere.com and choose a **Custom** plan:
   - web apps: **2**
   - always-on tasks: **1**
   - disk: **10 GB**
   - CPU: **5,000 seconds a day**
   - Postgres: **on, 2 GB**

   On 2026-12-24 the price calculator showed **€21.45 a month** for this plan. Paid plans can be
   refunded within 30 days.
2. On the **Databases** tab, set the Postgres superuser password. Note the host and port it
   shows.
3. On the **Account → API token** tab, create a token. The `pa` command below needs it.
4. Register a domain, for example `example.kg`. The site will be `www.example.kg` and the API
   `api.example.kg`. Both are pointed at PythonAnywhere in step 6. A bare domain (`example.kg`)
   cannot point at PythonAnywhere directly; set it to redirect to `www.example.kg` at the
   registrar (PythonAnywhere's help page "NakedDomains" explains the options).

## 2. Database

In a PythonAnywhere **Bash console**, use the host and port from the Databases tab:

```bash
psql -h <host> -p <port> -U super
```

```sql
CREATE ROLE usta LOGIN PASSWORD '<a new password for the app>';
CREATE DATABASE usta OWNER usta;
\c usta
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- search needs it
SHOW server_version;
SHOW max_connections;
```

If `CREATE EXTENSION` fails, ask PythonAnywhere support for `pg_trgm` before going further.
Without it the migrations stop.

## 3. Code and Python

```bash
git clone https://github.com/gargantuahad/USTA1.git ~/USTA1
cd ~/USTA1/backend
python3.12 -m venv venv
venv/bin/pip install -r requirements.txt
mkdir -p ~/usta-media ~/backups
```

## 4. API settings: `~/USTA1/backend/.env`

Start from `.env.example` and change these values. Create the two secrets on the server with
`venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"`, so they never pass
through a chat or email.

```ini
# "production" refuses to start until a real payment provider is connected.
ENVIRONMENT=staging
SECRET_KEY=<generated>
PAYMENT_WEBHOOK_SECRET=<generated>
ACCESS_TOKEN_EXPIRE_MINUTES=15

POSTGRES_SERVER=<host>
POSTGRES_PORT=<port>
POSTGRES_USER=usta
POSTGRES_PASSWORD=<the app password from step 2>
POSTGRES_DB=usta
# One API process and the worker, 10 connections each at most.
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=5

ALLOWED_HOSTS=api.example.kg
FRONTEND_URL=https://www.example.kg
BACKEND_CORS_ORIGINS=
# Visitors' addresses, for rate limits and logs. Check it in step 8.
UNIX_SOCKET_PROXY_HOPS=2

RATE_LIMIT_BACKEND=memory
WEB_CONCURRENCY=1

MEDIA_STORAGE=local
MEDIA_DIR=/home/USERNAME/usta-media

SMTP_HOST=<your email provider>
SMTP_PORT=587
SMTP_USER=<...>
SMTP_PASSWORD=<...>
EMAILS_FROM_EMAIL=no-reply@example.kg

LOG_FORMAT=json
# SENTRY_DSN=<when you have a Sentry project>
```

Then create the tables and the first admin:

```bash
cd ~/USTA1/backend
venv/bin/alembic upgrade head
venv/bin/python -m app.cli create-admin you@example.kg --name "Your name"
```

## 5. Website: Node and the build

Install nvm by following https://github.com/nvm-sh/nvm, then:

```bash
nvm install 22
cd ~/USTA1/frontend
npm ci
npm run build
```

Create `~/USTA1/frontend/.env.production.local`:

```ini
API_URL=https://api.example.kg
SITE_URL=https://www.example.kg
# true only when the pilot is open to the public and search engines may list it
ALLOW_INDEXING=false
```

If `npm run build` runs out of memory or CPU seconds in the console, ask PythonAnywhere support,
or build it in GitHub Actions and copy `.next` over.

## 6. Websites, domain and HTTPS

In a fresh Bash console, install PythonAnywhere's command-line tool with
`pip install --upgrade pythonanywhere`. It may print an error about typing-extensions, which can be
ignored. It uses the API token from step 1 on its own.

```bash
pa website create --domain api.example.kg \
  --command '/home/USERNAME/USTA1/ops/pythonanywhere/api.sh ${DOMAIN_SOCKET}'
pa website create --domain www.example.kg \
  --command '/home/USERNAME/USTA1/ops/pythonanywhere/web.sh ${DOMAIN_SOCKET}'
pa website get --domain api.example.kg
pa website get --domain www.example.kg
```

`pa website get --domain ...` shows a `cname` value and the paths of the site's logs. At your
domain registrar, create a CNAME record for each domain pointing at its `cname` value. Once DNS
works, turn on HTTPS:

```bash
pa website create-autorenew-cert --domain api.example.kg
pa website create-autorenew-cert --domain www.example.kg
```

On start, the website prints a warning that `next start` does not work with standalone output.
That warning is about `next start`; `socket-server.mjs` does not use it.

## 7. Background jobs and backups

On the **Tasks** tab:

- **Always-on task:** `/home/USERNAME/USTA1/ops/pythonanywhere/worker.sh`
- **Scheduled task, hourly:** `/home/USERNAME/USTA1/ops/pythonanywhere/backup.sh`. It writes to
  `~/backups` and keeps 7 days of dumps.

Once a week, download the newest dump from the **Files** tab and keep it off PythonAnywhere. Once a
month, check that it restores: run `ops/restore-drill.sh` on it with the superuser login (see
DEPLOYMENT.md, "Backups").

## 8. Checks after the first deploy

1. `curl https://api.example.kg/health` returns `"status":"healthy"`. `https://www.example.kg`
   shows the home page in Russian.
2. **Visitors' addresses.** Enter a wrong password once from your phone (on mobile data) and once
   from a computer. The API's server log must show each device's own address as `client`, not the
   server's. `pa website get --domain api.example.kg` shows where the log is
   (`/var/log/api.example.kg.server.log`). If it shows the same address both times, adjust
   `UNIX_SOCKET_PROXY_HOPS`: it counts the proxies that add an entry to `X-Forwarded-For`.
   Otherwise everyone shares one rate limit and a few failed logins lock out the whole site.
3. Upload a large phone photo (5–8 MB) to a gig. PythonAnywhere does not publish its upload size
   limit.
4. Search for a gig by a word in its description.
5. Open the site from Bishkek and Osh on MEGA, O! and Beeline, and note how fast it loads.

## Releasing an update

```bash
~/USTA1/ops/pythonanywhere/backup.sh
cd ~/USTA1 && git pull --ff-only
cd backend && venv/bin/pip install -r requirements.txt && venv/bin/alembic upgrade head
cd ../frontend && npm ci && npm run build
pa website reload --domain api.example.kg
pa website reload --domain www.example.kg
```

Then restart the always-on task on the Tasks tab. Migrations follow the same rules as in
DEPLOYMENT.md: expand first, contract in a later release. To roll back, check out the previous
commit and rebuild. Never run `alembic downgrade` on live data.

## Moving off PythonAnywhere

Everything here moves with a dump and a folder. Restore the newest dump with `pg_restore` (see
`ops/restore-drill.sh`) and copy `~/usta-media` to the new server or bucket. Then follow
DEPLOYMENT.md.
