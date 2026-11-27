"""SMTP sending (specs/backend/09_notifications_messages.md): smtplib from the standard library,
SSL or STARTTLS, 20 second timeout, one connection reused for a batch. The account comes from the
admin Settings page (mail.*). Errors are reduced to their class name and a short message; the
password never appears in an error or a log."""
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

TIMEOUT = 20


class MailNotConfigured(Exception):
    pass


def account(db) -> dict:
    from ..settings_admin import get_settings
    s = get_settings(db, "mail.")
    if not (s.get("mail.smtp_host") and s.get("mail.smtp_port") and s.get("mail.from_address")):
        raise MailNotConfigured("mail is not set up on the Settings page")
    return s


def safe_error(e: Exception) -> str:
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return "SMTPAuthenticationError: the mail server refused the login"
    text = str(e).replace("\n", " ")[:300]
    return f"{type(e).__name__}: {text}" if text else type(e).__name__


class SmtpBatch:
    """with SmtpBatch(account) as smtp: smtp.send(...) - one connection for many messages."""

    def __init__(self, acct: dict):
        self.a = acct
        self.server = None

    def __enter__(self):
        host, port = self.a["mail.smtp_host"], int(self.a["mail.smtp_port"])
        security = self.a.get("mail.smtp_security") or ("ssl" if port == 465 else "starttls")
        ctx = ssl.create_default_context()
        if security == "ssl":
            self.server = smtplib.SMTP_SSL(host, port, context=ctx, timeout=TIMEOUT)
        else:
            self.server = smtplib.SMTP(host, port, timeout=TIMEOUT)
            if security == "starttls":
                self.server.starttls(context=ctx)
        if self.a.get("mail.smtp_username"):
            self.server.login(self.a["mail.smtp_username"], self.a.get("mail.smtp_password") or "")
        return self

    def send(self, *, to: str, subject: str, text: str, html: str | None) -> str:
        msg = EmailMessage()
        msg["From"] = formataddr((self.a.get("mail.from_name") or "DCAB", self.a["mail.from_address"]))
        msg["To"] = to
        msg["Subject"] = subject
        msg["Message-ID"] = make_msgid(domain=self.a["mail.from_address"].split("@")[1])
        msg["Auto-Submitted"] = "auto-generated"
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
        self.server.send_message(msg)
        return msg["Message-ID"]

    def __exit__(self, *exc):
        try:
            if self.server is not None:
                self.server.quit()
        except Exception:
            pass
        return False
