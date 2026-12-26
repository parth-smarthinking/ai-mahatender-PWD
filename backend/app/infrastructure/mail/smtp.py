"""Handing an email to the mail server (Python's own smtplib).

Where it goes is settled by the settings, not the code: locally SMTP_HOST is Mailpit (every
email is caught at http://localhost:8025), in production a real mail server.
"""

import smtplib
from email.message import EmailMessage

from app.core.config import Settings


class MailNotConfigured(RuntimeError):
    pass


def send(settings: Settings, message: EmailMessage) -> None:
    """Hand the email to the mail server. Raises on any failure (blocking: run in a thread)."""
    if not settings.smtp_host:
        raise MailNotConfigured("mail server not configured (SMTP_HOST is empty)")
    smtp_class = smtplib.SMTP_SSL if settings.smtp_ssl else smtplib.SMTP
    with smtp_class(
        settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds
    ) as server:
        if settings.smtp_tls and not settings.smtp_ssl:
            server.starttls()
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        server.send_message(message)
