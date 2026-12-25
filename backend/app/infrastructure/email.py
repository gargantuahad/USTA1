"""Outgoing email. SMTP when SMTP_HOST is set. Without it, emails are written to the log in
development and dropped when deployed (their links would let a log reader into accounts)."""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from starlette.concurrency import run_in_threadpool

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


class EmailSender(Protocol):
    async def send(self, email: Email) -> None: ...


class LogEmailSender:
    async def send(self, email: Email) -> None:
        logger.warning("Email not sent (no SMTP_HOST). To: %s | %s\n%s", email.to, email.subject, email.body)


class DisabledEmailSender:
    async def send(self, email: Email) -> None:
        logger.warning("Email dropped, SMTP_HOST is not set: %s", email.subject)


class SmtpEmailSender:
    async def send(self, email: Email) -> None:
        await run_in_threadpool(self._send_sync, email)

    def _send_sync(self, email: Email) -> None:
        message = EmailMessage()
        message["From"] = f"{settings.EMAILS_FROM_NAME} <{settings.EMAILS_FROM_EMAIL}>"
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body)
        assert settings.SMTP_HOST is not None
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
            if settings.SMTP_TLS:
                smtp.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(message)


def get_email_sender() -> EmailSender:
    """FastAPI dependency; tests override it to capture emails."""
    if settings.SMTP_HOST:
        return SmtpEmailSender()
    return LogEmailSender() if settings.email_enabled else DisabledEmailSender()


async def send_safely(sender: EmailSender, email: Email) -> None:
    """Background-task wrapper: a mail failure must not surface as an API error."""
    try:
        await sender.send(email)
    except Exception:
        logger.exception("Failed to send email %r to %s", email.subject, email.to)
