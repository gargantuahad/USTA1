import ipaddress
import secrets
from typing import Annotated, Any, Literal, Self
from urllib.parse import quote

from pydantic import AnyHttpUrl, BeforeValidator, Field, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_list(v: Any) -> list[str] | str:
    """Accept a comma-separated string or a JSON list from the environment."""
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


# Kept for backwards compatibility with existing imports.
parse_cors = parse_list

Environment = Literal["local", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # "staging" and "production" refuse to start with development defaults (see the validator).
    ENVIRONMENT: Environment = "local"

    API_V1_STR: str = "/api/v1"
    # Required outside local/test. The random fallback logs everyone out on each restart.
    SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    # A refresh token that was just rotated is accepted again for this long, while its sign-in is
    # still active. Without it, a response lost on the way (a page navigating away mid-refresh, a
    # dropped mobile connection) looks like a stolen token and signs the user out everywhere.
    REFRESH_REUSE_GRACE_SECONDS: int = Field(default=30, ge=0, le=300)
    EMAIL_VERIFICATION_EXPIRE_HOURS: int = 48
    PASSWORD_RESET_EXPIRE_MINUTES: int = 60
    PROJECT_NAME: str = "Usta Marketplace"
    DEBUG: bool = False
    VERSION: str = "1.0.0"
    # "json" (one object per line, for log platforms) is the default in staging and production.
    LOG_FORMAT: Literal["text", "json"] | None = None
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # The build being run, e.g. the git commit (the Docker images set it). Shown by /health and
    # attached to error reports.
    RELEASE: str = "dev"
    # Error reporting (app/core/sentry.py). Off when empty. Traces sample a share of requests
    # for performance data; 0 sends none.
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = Field(default=0.0, ge=0.0, le=1.0)

    # Public URL of the web app, used in links inside emails.
    FRONTEND_URL: str = "http://localhost:3000"
    # Host headers the API answers to (TrustedHostMiddleware). "*" only in local/test.
    ALLOWED_HOSTS: Annotated[list[str] | str, BeforeValidator(parse_list)] = ["*"]
    # Addresses or networks (CIDR) of the proxies in front of the API: the load balancer and
    # the web app servers, whose /api/v1 rewrite forwards every browser request. Only their
    # X-Forwarded-For header is believed. Without this every user shares one rate-limit
    # bucket (the proxy's address); with too much, clients can pick their own address.
    TRUSTED_PROXIES: Annotated[list[str] | str, BeforeValidator(parse_list)] = ["127.0.0.1", "::1"]
    # Only for an API served on a unix socket behind the host's proxies (PythonAnywhere; see
    # app/api/unix_socket_proxy.py), where there is no proxy address to check: how many proxies
    # append to X-Forwarded-For on the way in. The client is that many entries from the right.
    # 0 turns it off.
    UNIX_SOCKET_PROXY_HOPS: int = Field(default=0, ge=0, le=10)

    # Database
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "usta_marketplace"
    # Connections each API or worker process keeps open, and how many more it may open under
    # load. Every process has its own pool (the API runs WEB_CONCURRENCY processes): processes x
    # (size + overflow) must stay below the server's max_connections (100 by default), with
    # room left for migrations and psql.
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=100)
    # Seconds a request waits for a free connection before failing with an error.
    DB_POOL_TIMEOUT: float = Field(default=10.0, gt=0, le=60)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    # CORS
    BACKEND_CORS_ORIGINS: Annotated[list[AnyHttpUrl] | str, BeforeValidator(parse_list)] = [
        AnyHttpUrl("http://localhost:3000"),
        AnyHttpUrl("http://localhost:8000"),
    ]

    # Email. Without SMTP_HOST, emails are written to the log instead of being sent.
    SMTP_TLS: bool = True
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: str = "no-reply@usta.local"
    EMAILS_FROM_NAME: str = "Usta"

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    # Managed Redis usually needs a password, and often TLS.
    REDIS_PASSWORD: str = ""
    REDIS_TLS: bool = False

    @property
    def REDIS_URL(self) -> str:
        scheme = "rediss" if self.REDIS_TLS else "redis"
        auth = f":{quote(self.REDIS_PASSWORD, safe='')}@" if self.REDIS_PASSWORD else ""
        return f"{scheme}://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # Hosts that image, video and attachment URLs may point to (your CDN or storage bucket).
    # Empty allows any https host; set it before launch so users cannot embed arbitrary links.
    MEDIA_ALLOWED_HOSTS: Annotated[list[str] | str, BeforeValidator(parse_list)] = []
    # Serve /docs and the OpenAPI schema. Off by default in staging and production.
    ENABLE_DOCS: bool | None = None

    # Uploaded images (app/application/media.py). "local" keeps them in MEDIA_DIR and the API serves
    # them at /api/v1/media (one server, or a shared volume); "s3" puts them in S3_BUCKET on any
    # S3-compatible storage, credentials from the usual AWS_* variables or the machine's role.
    MEDIA_STORAGE: Literal["local", "s3"] = "local"
    MEDIA_DIR: str = "media"
    # Where uploaded files are publicly reachable: the CDN or bucket address for "s3". Default for
    # "local": FRONTEND_URL + /api/v1/media, through the web app's proxy.
    MEDIA_PUBLIC_URL: str | None = None
    S3_BUCKET: str | None = None
    S3_ENDPOINT_URL: str | None = None
    S3_REGION: str | None = None
    # Largest upload accepted, before processing. Images are stored at most IMAGE_MAX_SIDE pixels
    # on their longer side.
    UPLOAD_MAX_BYTES: int = Field(default=10 * 1024 * 1024, ge=1024)
    IMAGE_MAX_SIDE: int = Field(default=1600, ge=200, le=4000)

    # Rate limiting. "memory" counts per process (fine for one worker); use "redis" when the
    # API runs as several processes or machines so they share the counters.
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_BACKEND: Literal["memory", "redis"] = "memory"
    # How many API processes run (uvicorn reads WEB_CONCURRENCY too). Outside local/test the
    # "memory" backend is allowed only when this says 1: one process, one set of counters.
    WEB_CONCURRENCY: int | None = Field(default=None, ge=1)

    # Payments. "fake" is a built-in stand-in for development and tests: it signs webhooks like
    # a real provider but moves no money. Production refuses to start with it.
    PAYMENT_PROVIDER: Literal["fake"] = "fake"
    # Shared secret for verifying provider webhooks. Required outside local/test.
    PAYMENT_WEBHOOK_SECRET: str = ""
    PAYMENT_PENDING_EXPIRE_HOURS: int = 24
    # Smallest payout worth sending (smallest currency unit). Smaller balances wait.
    PAYOUT_MIN_AMOUNT: int = 100_000
    # Provider calls (refunds, payouts) are retried this many times before a person is needed.
    PAYMENT_MAX_ATTEMPTS: int = 5

    # Escrow and fees
    # The one currency this deployment prices, charges and pays out in (ISO 4217). The pilot is
    # Kyrgyzstan: KGS, in tyiyn (100 tyiyn = 1 som). Other countries get their own deployment
    # until multi-currency payouts are designed.
    CURRENCY: str = Field(default="KGS", pattern=r"^[A-Z]{3}$")
    PLATFORM_FEE_PERCENT: int = 10
    ESCROW_HOLD_DAYS: int = 14
    AUTO_RELEASE_DAYS: int = 3

    # Pagination
    DEFAULT_LIMIT: int = 20
    MAX_LIMIT: int = 100

    @property
    def docs_enabled(self) -> bool:
        return self.ENABLE_DOCS if self.ENABLE_DOCS is not None else not self.is_deployed

    @property
    def media_base_url(self) -> str:
        default = f"{self.FRONTEND_URL.rstrip('/')}{self.API_V1_STR}/media"
        return (self.MEDIA_PUBLIC_URL or default).rstrip("/")

    @property
    def log_format(self) -> Literal["text", "json"]:
        return self.LOG_FORMAT or ("json" if self.is_deployed else "text")

    @property
    def is_deployed(self) -> bool:
        return self.ENVIRONMENT in ("staging", "production")

    @field_validator("TRUSTED_PROXIES")
    @classmethod
    def _check_proxies(cls, value: list[str]) -> list[str]:
        for entry in value:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError:
                raise ValueError(f"TRUSTED_PROXIES: {entry!r} is not an IP address or network") from None
        return value

    @model_validator(mode="after")
    def _check_deployed_settings(self) -> Self:
        if not self.is_deployed:
            if not self.SECRET_KEY:
                self.SECRET_KEY = secrets.token_urlsafe(32)
            if not self.PAYMENT_WEBHOOK_SECRET:
                self.PAYMENT_WEBHOOK_SECRET = secrets.token_urlsafe(32)
            return self
        problems = []
        if len(self.SECRET_KEY) < 32:
            problems.append("SECRET_KEY must be set to at least 32 characters")
        if self.POSTGRES_PASSWORD in ("", "postgres", "change-me"):
            problems.append("POSTGRES_PASSWORD must not be a development default")
        if "*" in self.ALLOWED_HOSTS:
            problems.append("ALLOWED_HOSTS must list the real host names")
        if self.RATE_LIMIT_BACKEND != "redis" and self.WEB_CONCURRENCY != 1:
            problems.append(
                "RATE_LIMIT_BACKEND must be 'redis' unless the API runs one process (WEB_CONCURRENCY=1)"
            )
        if not self.SMTP_HOST:
            problems.append("SMTP_HOST must be set so verification emails are sent")
        if len(self.PAYMENT_WEBHOOK_SECRET) < 32:
            problems.append("PAYMENT_WEBHOOK_SECRET must be set to at least 32 characters")
        if self.MEDIA_STORAGE == "s3" and not (self.S3_BUCKET and self.MEDIA_PUBLIC_URL):
            problems.append("MEDIA_STORAGE=s3 needs S3_BUCKET and MEDIA_PUBLIC_URL")
        if not self.media_base_url.startswith("https://"):
            problems.append("uploaded media must be served over https (MEDIA_PUBLIC_URL or FRONTEND_URL)")
        if self.ENVIRONMENT == "production" and self.PAYMENT_PROVIDER == "fake":
            problems.append("PAYMENT_PROVIDER cannot be 'fake' in production")
        if problems:
            raise ValueError(f"Unsafe {self.ENVIRONMENT} settings: " + "; ".join(problems))
        return self


settings = Settings()
