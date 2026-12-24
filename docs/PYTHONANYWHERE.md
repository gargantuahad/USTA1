# Running the pilot on PythonAnywhere

A low-cost way to put Usta online for the Kyrgyzstan pilot. Everything runs in one account on
PythonAnywhere's EU site (eu.pythonanywhere.com), and the code comes from GitHub. For the full
production setup (Docker, managed database, Redis, object storage) see
[DEPLOYMENT.md](DEPLOYMENT.md); this guide covers only what is different here.

| Part | Where on PythonAnywhere | Started by |
|---|---|---|
| Website (Next.js) and API (FastAPI) | one website, `USERNAME.eu.pythonanywhere.com` | `ops/pythonanywhere/site.sh` |
| Background jobs | always-on task | `ops/pythonanywhere/worker.sh` |
| Database backups | hourly scheduled task | `ops/pythonanywhere/backup.sh` |
| PostgreSQL | the account's Postgres server | — |
| Uploaded photos | the account's disk, served by the API | — |

The website answers on the unix socket PythonAnywhere gives it and forwards `/api/v1` to the API
on a local port, so the API is not reachable from outside. PythonAnywhere's Postgres does not
accept connections from outside either, which is why the API has to run here too.

`USERNAME` stands for your PythonAnywhere user name.

## What you give up compared with DEPLOYMENT.md

- **No point-in-time recovery.** PythonAnywhere protects Postgres against hardware failure but
  cannot roll it back to a moment. After a bad migration or a deleted table you restore the last
  hourly dump, so up to an hour of data is lost.
- **The website system is beta.** PythonAnywhere calls it "ASGI (beta)" and warns that the
  commands and the price may still change.
- **No Redis.** The API runs as one process and keeps rate-limit counters in memory
  (`RATE_LIMIT_BACKEND=memory`, `WEB_CONCURRENCY=1`). They reset when the site restarts.
- **Capacity.** One API process is enough for a pilot with a few hundred users. Before a wider
  launch, run the load test (`backend/scripts/loadtest.py`).

This setup passed the browser tests on a development machine behind a stand-in for
PythonAnywhere's proxy. It has not run on PythonAnywhere yet: step 8 lists what to check there.

## 1. Account (you do this)

1. Sign up at https://eu.pythonanywhere.com with a **Custom** plan:
   - web apps: **1**, web workers: **3** (the minimum)
   - always-on tasks: **1**
   - disk: **5 GB**
   - CPU: **5,000 seconds a day**
   - Postgres: **on, 1 GB**

   The price calculator showed **€17.00 a month** for this on 2026-12-24. The pricing page
   promises a 30-day money-back guarantee.
2. On the **Databases** tab, set the Postgres superuser password. Note the host and port.
3. On the **Account → API token** tab, create a token. The `pa` command in step 6 finds it by
   itself.
4. Have an email account that can send mail over SMTP: sign-up and password-reset links go
   through it, and the API does not start without one.

A domain is not needed to begin. See "Your own domain" below.

## 2. Database

In a PythonAnywhere **Bash console**, with the host and port from the Databases tab:

```bash
psql -h <host> -p <port> -U super postgres
```

```sql
CREATE ROLE usta LOGIN;
\password usta
CREATE DATABASE usta OWNER usta;
\c usta
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- search needs it
SHOW server_version;
SHOW max_connections;
```

`\password` asks for the app's new password without leaving it in the history. If
`CREATE EXTENSION` fails, ask PythonAnywhere support for `pg_trgm` before going on: without it the
migrations stop.

## 3. Code and Python

```bash
git clone https://github.com/gargantuahad/USTA1.git ~/USTA1
cd ~/USTA1/backend
python3.12 -m venv venv
venv/bin/pip install -r requirements.txt
mkdir -p ~/usta-media ~/backups
```

## 4. API settings: `~/USTA1/backend/.env`

Create the two secrets on the server with
`venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"`, so they never pass
through a chat or email. Keep the file private: `chmod 600 .env`.

```ini
# "production" refuses to start until a real payment provider is connected.
ENVIRONMENT=staging
SECRET_KEY=<generated>
PAYMENT_WEBHOOK_SECRET=<generated>

POSTGRES_SERVER=<host>
POSTGRES_PORT=<port>
POSTGRES_USER=usta
POSTGRES_PASSWORD=<the app password from step 2>
POSTGRES_DB=usta
# The API and the worker may each open up to 10. Keep 20 below max_connections from step 2.
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=5

# Only the website, on the same machine, calls the API.
ALLOWED_HOSTS=127.0.0.1
FRONTEND_URL=https://USERNAME.eu.pythonanywhere.com

RATE_LIMIT_BACKEND=memory
WEB_CONCURRENCY=1

MEDIA_STORAGE=local
MEDIA_DIR=/home/USERNAME/usta-media

SMTP_HOST=<your email provider>
SMTP_PORT=587
SMTP_USER=<...>
SMTP_PASSWORD=<...>
EMAILS_FROM_EMAIL=<the address it sends from>

LOG_FORMAT=json
# SENTRY_DSN=<when you have a Sentry project>
```

Then create the tables and the first admin:

```bash
venv/bin/alembic upgrade head
venv/bin/python -m app.cli create-admin you@example.com --name "Your name"
```

## 5. Website: Node and the build

Install nvm by following https://github.com/nvm-sh/nvm, open a new console, then:

```bash
nvm install 22
cd ~/USTA1/frontend
npm ci
npm run build
```

Create `~/USTA1/frontend/.env.production.local`:

```ini
SITE_URL=https://USERNAME.eu.pythonanywhere.com
# true only when the pilot is open to the public and search engines may list it
ALLOW_INDEXING=false
```

PythonAnywhere stops any process that uses more than 3 GB of memory. If the build hits that,
build elsewhere and copy `.next` over.

## 6. Start the site

In a fresh Bash console, install PythonAnywhere's command-line tool. It may print an error about
typing-extensions, which PythonAnywhere says to ignore.

```bash
pip install --upgrade pythonanywhere
pa website create --domain USERNAME.eu.pythonanywhere.com \
  --command '/home/USERNAME/USTA1/ops/pythonanywhere/site.sh ${DOMAIN_SOCKET}'
```

`pa website get --domain USERNAME.eu.pythonanywhere.com` shows the paths of the logs. The site can
answer 404 for the first few seconds. A warning that `next start` does not work with standalone
output is expected: the site does not use `next start`.

## 7. Background jobs and backups

On the **Tasks** tab:

- **Always-on task:** `/home/USERNAME/USTA1/ops/pythonanywhere/worker.sh`
- **Scheduled task, hourly:** `/home/USERNAME/USTA1/ops/pythonanywhere/backup.sh`. It writes to
  `~/backups` and keeps 7 days of dumps. Run it once by hand first and check that it prints a
  file name.

Once a week, download the newest dump from the **Files** tab and keep it off PythonAnywhere. Once
a month, check that it restores with `ops/restore-drill.sh`, using the superuser login (see
DEPLOYMENT.md, "Backups").

## 8. Checks after the first deploy

1. The site shows the home page in Russian, with the categories. The categories come from the API.
2. **Visitors' addresses.** Enter a wrong password once from a phone on mobile data and once from
   a computer. The server log must show two different `client` addresses, the devices' own. If they
   are the same, everyone shares one rate limit and a few wrong passwords lock out the whole site.
3. Register a new account and check that the confirmation email arrives.
4. Upload a large phone photo (5–8 MB) to a gig. PythonAnywhere does not publish an upload limit.
5. Search for a gig by a word in its description.
6. Open the site from Bishkek and Osh on MEGA, O! and Beeline, and note how fast it loads.

If the API cannot listen on a local port there, run it as a second website on its own domain with
`ops/pythonanywhere/api.sh`. Set `API_URL` for the website, `ALLOWED_HOSTS` to that domain and
`UNIX_SOCKET_PROXY_HOPS=2` (see `backend/app/api/unix_socket_proxy.py`).

## Your own domain

Register a domain, for example `example.kg`, and use `www.example.kg` for the site. A bare domain
needs a redirect to `www`, usually set at the registrar.

```bash
pa website create --domain www.example.kg \
  --command '/home/USERNAME/USTA1/ops/pythonanywhere/site.sh ${DOMAIN_SOCKET}'
pa website get --domain www.example.kg
```

The second command shows a `cname` value. Create a CNAME record for `www` with it at the registrar.
Once DNS works, run `pa website create-autorenew-cert --domain www.example.kg`, change
`FRONTEND_URL` and `SITE_URL` to `https://www.example.kg`, and reload the site. Delete the old
website with `pa website delete`: the plan has room for one.

## Releasing an update

```bash
~/USTA1/ops/pythonanywhere/backup.sh
cd ~/USTA1 && git pull --ff-only
cd backend && venv/bin/pip install -r requirements.txt && venv/bin/alembic upgrade head
cd ../frontend && npm ci && npm run build
pa website reload --domain USERNAME.eu.pythonanywhere.com
```

Then restart the always-on task on the Tasks tab. The site can show errors for a few minutes while
it builds, so release at a quiet hour. Migrations follow the same rules as in DEPLOYMENT.md. To
roll back, check out the previous commit and rebuild. Never run `alembic downgrade` on live data.

## Moving off PythonAnywhere

Everything here moves with a dump and a folder. Restore the newest dump with `pg_restore` (see
`ops/restore-drill.sh`), copy `~/usta-media` to the new server or bucket, then follow DEPLOYMENT.md.
