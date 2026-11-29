"""Outgoing email.

Two interchangeable backends, chosen with AIRA_EMAIL_BACKEND:

  console (default) - the email is written to the backend log instead of being sent. Used for local
                      development: the 6-digit code appears in the terminal running the backend.
  smtp              - the email is delivered through an SMTP server (AIRA_SMTP_HOST, AIRA_SMTP_PORT,
                      AIRA_SMTP_USERNAME, AIRA_SMTP_PASSWORD, AIRA_SMTP_USE_TLS / AIRA_SMTP_USE_SSL,
                      AIRA_EMAIL_FROM). Used when real delivery is needed, e.g. the final demonstration.

Callers only use `send_email(...)`; switching backend is a configuration change, not a code change.
"""
import logging
import smtplib
import ssl
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from typing import Protocol

from app.config import get_settings
from app.models._common import utcnow

log = logging.getLogger("aira.email")


class EmailDeliveryError(RuntimeError):
    """The message could not be handed to the mail server."""


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    body: str
    sent_at: datetime = field(default_factory=utcnow)


class EmailBackend(Protocol):
    def send(self, message: OutgoingEmail) -> None: ...


# Last few messages written by the console backend (lets automated tests read the code; never used by the app itself).
console_outbox: deque[OutgoingEmail] = deque(maxlen=50)


class ConsoleBackend:
    def send(self, message: OutgoingEmail) -> None:
        console_outbox.append(message)
        log.warning(
            "\n=================== AIRA EMAIL (development: not actually sent) ===================\n"
            "To: %s\nSubject: %s\n\n%s\n"
            "===================================================================================",
            message.to, message.subject, message.body,
        )


class SmtpBackend:
    def send(self, message: OutgoingEmail) -> None:
        s = get_settings()
        if not s.smtp_host:
            raise EmailDeliveryError("AIRA_EMAIL_BACKEND is 'smtp' but AIRA_SMTP_HOST is not set")
        msg = EmailMessage()
        msg["From"] = s.email_from
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.body)
        try:
            if s.smtp_use_ssl:
                server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=ssl.create_default_context())
            else:
                server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
            with server:
                if s.smtp_use_tls and not s.smtp_use_ssl:
                    server.starttls(context=ssl.create_default_context())
                if s.smtp_username:
                    server.login(s.smtp_username, s.smtp_password)
                server.send_message(msg)
        except (smtplib.SMTPException, OSError) as e:
            raise EmailDeliveryError(f"SMTP delivery failed: {e.__class__.__name__}") from e
        log.info("Email sent to %s (%s)", message.to, message.subject)


def get_backend() -> EmailBackend:
    name = get_settings().email_backend.strip().lower()
    if name == "smtp":
        return SmtpBackend()
    if name != "console":
        log.warning("Unknown AIRA_EMAIL_BACKEND '%s'; falling back to console", name)
    return ConsoleBackend()


def send_email(to: str, subject: str, body: str) -> None:
    """Send one plain-text email. Raises EmailDeliveryError if delivery fails."""
    get_backend().send(OutgoingEmail(to=to, subject=subject, body=body))
