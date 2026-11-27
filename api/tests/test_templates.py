"""BE-09 email and SMS templates (specs/backend/09_notifications_messages.md): every template key queued
anywhere in app/ has subject, text and HTML files, renders with a sample payload, escapes HTML and
fails on a missing variable (StrictUndefined)."""
import pathlib
import re

import pytest
from jinja2 import UndefinedError

from app.services.templates import TEMPLATE_DIR, render_email, render_sms

APP = pathlib.Path(__file__).resolve().parent.parent / "app"
KEY = r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)?"
PATTERNS = [
    re.compile(rf"template\s*=\s*[\"']({KEY})[\"']"),          # notify(..., template="x.y") / queue_email(...)
    re.compile(rf"TEMPLATE\s*=\s*[\"']({KEY})[\"']"),           # module constants
    re.compile(rf"'email',\s*[^,]+,\s*[^,]+,\s*[^,]+,\s*'({KEY})'"),  # INSERT ... SELECT 'email', ..., 'key'
]
SAMPLE = {"subject": "Sample subject", "body": "Hello Sample,\n\nLine one.\n\nOpen {link} please.",
          "link": "https://dcaban.org/sample?token=abc", "member_no": "DCAB-2026-00001",
          "valid_until": "31 Dec 2026", "receipt_no": "RCPT-0001"}


def queued_keys() -> set[str]:
    keys = set()
    for path in APP.rglob("*.py"):
        src = path.read_text(encoding="utf-8")
        for p in PATTERNS:
            keys.update(p.findall(src))
    return keys


def test_scan_finds_the_known_keys():
    keys = queued_keys()
    assert {"auth.verify_email", "membership.renewal_reminder", "contact.reply", "broadcast.general",
            "certificate_issued", "payment.receipt"} <= keys
    assert len(keys) >= 30


@pytest.mark.parametrize("key", sorted(queued_keys()))
def test_every_queued_key_has_three_files_and_renders(key):
    for suffix in (".subject.txt", ".txt", ".html"):
        assert (TEMPLATE_DIR / "email" / f"{key}{suffix}").is_file(), f"missing email/{key}{suffix}"
    subject, text_body, html = render_email(key, dict(SAMPLE))
    assert subject and text_body.strip() and html.lstrip().lower().startswith("<!doctype html>")
    assert "#13294b" in html and "http://" not in html and "<img" not in html.lower()  # layout, no outside images


def test_html_escapes_names():
    _, text_body, html = render_email("broadcast.general", {"subject": "Hi", "body": "Hello <b>x</b>,"})
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html
    assert "<b>x</b>" in text_body  # plain text keeps it as written


def test_missing_variable_fails():
    with pytest.raises(UndefinedError):
        render_email("auth.verify_email", {"subject": "Confirm", "body": "Confirm {link}"})  # no link
    with pytest.raises(UndefinedError):
        render_sms("payment.receipt", {})


def test_sms_texts_short():
    for key in ("membership.renewal_reminder", "payment.receipt"):
        assert len(render_sms(key, dict(SAMPLE))) < 160
    assert not (TEMPLATE_DIR / "sms" / "auth.verify_email.txt").exists()  # email-only
