"""The shortfall email: a fixed English template, sent over SMTP (Python's own smtplib).

Where it goes is settled by the settings, not the code: locally SMTP_HOST is Mailpit (every
email is caught at http://localhost:8025), in production a real mail server, and then the email
reaches the address the officer typed in the popup.
"""

import html
import smtplib
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from app.core.config import Settings


class MailNotConfigured(RuntimeError):
    pass


@dataclass(frozen=True)
class LetterItem:
    name: str
    reason: str = ""  # why it is asked for
    status: str = ""  # "Missing or not met" or "Not verified"; "" if the officer added it
    tender_page: int | None = None  # where the tender asks for it


@dataclass(frozen=True)
class ShortfallLetter:
    bidder: str
    tender_ref: str
    tender_title: str
    missing: list[LetterItem]
    reply_by: date | None
    office: str  # the department that sends it, for the signature


def _reply_by(letter: ShortfallLetter) -> str:
    return letter.reply_by.strftime("%d %B %Y") if letter.reply_by else ""


def subject(letter: ShortfallLetter) -> str:
    return f"Shortfall documents - Tender {letter.tender_ref}"


def plain_text(letter: ShortfallLetter) -> str:
    items = "\n".join(
        f"  {i}. {item.name}" + (f"\n     Reason: {item.reason}" if item.reason else "")
        for i, item in enumerate(letter.missing, 1)
    )
    when = (
        f"Please submit these documents on or before {_reply_by(letter)}."
        if letter.reply_by
        else "Please submit these documents at the earliest."
    )
    return (
        f"Dear {letter.bidder},\n\n"
        f"Subject: Shortfall documents for Tender {letter.tender_ref}\n"
        f"Tender: {letter.tender_title}\n\n"
        "While examining your bid for the above tender, the following documents were found\n"
        "missing, incomplete or could not be verified:\n\n"
        f"{items}\n\n"
        f"{when} If they are not received, your bid will be evaluated on the documents\n"
        "already submitted.\n\n"
        "This is a system-generated email. Please do not reply to this address.\n\n"
        "Regards,\n"
        "Tender Officer\n"
        f"{letter.office}\n"
    )


def html_text(letter: ShortfallLetter) -> str:
    e = html.escape
    items = "".join(
        f"<li>{e(item.name)}" + (f"<br>Reason: {e(item.reason)}" if item.reason else "") + "</li>"
        for item in letter.missing
    )
    when = (
        f"Please submit these documents on or before <b>{e(_reply_by(letter))}</b>."
        if letter.reply_by
        else "Please submit these documents at the earliest."
    )
    return (
        '<div style="font-family:Arial,sans-serif;font-size:14px;color:#222;line-height:1.5">'
        f"<p>Dear {e(letter.bidder)},</p>"
        f"<p><b>Subject:</b> Shortfall documents for Tender {e(letter.tender_ref)}<br>"
        f"<b>Tender:</b> {e(letter.tender_title)}</p>"
        "<p>While examining your bid for the above tender, the following documents were found "
        "missing, incomplete or could not be verified:</p>"
        f"<ol>{items}</ol>"
        f"<p>{when} If they are not received, your bid will be evaluated on the documents "
        "already submitted.</p>"
        '<p style="color:#666;font-size:12px">This is a system-generated email. '
        "Please do not reply to this address.</p>"
        f"<p>Regards,<br>Tender Officer<br>{e(letter.office)}</p>"
        "</div>"
    )


def build_message(settings: Settings, to: str, letter: ShortfallLetter) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject(letter)
    message["From"] = settings.mail_from
    message["To"] = to
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="mahatender")
    message.set_content(plain_text(letter))
    message.add_alternative(html_text(letter), subtype="html")
    return message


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
