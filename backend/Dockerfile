# The API image. The worker and one-off commands run from the same image:
#   docker run IMAGE                                  the API on port 8000
#   docker run IMAGE python -m app.worker             the background worker
#   docker run IMAGE alembic upgrade head             release step, before the new API starts
#   docker run -it IMAGE python -m app.cli create-admin you@example.com --name "Admin"
# Configuration comes only from environment variables (see .env.example); no .env file is
# copied in. Several API processes per container: set WEB_CONCURRENCY (uvicorn reads it), and
# RATE_LIMIT_BACKEND=redis so they share the counters.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin usta
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini main.py ./
COPY alembic ./alembic
COPY app ./app

# The build's git commit, shown by /health and attached to error reports.
ARG RELEASE=dev
ENV RELEASE=$RELEASE

# Uploaded images when MEDIA_STORAGE=local; mount a volume here (docker-compose.yml does).
RUN mkdir /app/media && chown usta /app/media
ENV MEDIA_DIR=/app/media

USER usta
EXPOSE 8000
# Client addresses come from X-Forwarded-For only via TRUSTED_PROXIES (main.py), so uvicorn's
# own proxy-header handling is off.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
