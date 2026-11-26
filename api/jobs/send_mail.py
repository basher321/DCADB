"""Cron job: send queued emails with the mail account saved on the admin Settings page.

Runs every 5 minutes (cPanel cron, set up by tools/setup_cron.py). Retries failed sends with
back-off; gives up after 5 attempts. Prints one line with the counts.
"""
import jobenv

jobenv.load()

from app.db import SessionLocal  # noqa: E402
from app.mailer import send_queued  # noqa: E402

with SessionLocal() as db:
    result = send_queued(db, limit=100)
print(result)
