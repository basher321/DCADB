"""Create (or promote) the first super admin and print a one-time setup link.

usage (on the server, via tools/create_admin.py): create_admin.py <email> <full name...>

The account gets no usable password: the person opens the setup link (valid 24 hours, works
once) and chooses their own password on the website's reset-password page. The link is also
emailed when mail is set up; it is printed because mail is usually configured by this admin.
"""
import sys
from datetime import timedelta

import jobenv

jobenv.load()

from sqlalchemy import text  # noqa: E402

from app.auth import SITE_URL, audit, hasher, new_token, queue_email  # noqa: E402
from app.db import SessionLocal  # noqa: E402

if len(sys.argv) < 3 or "@" not in sys.argv[1]:
    sys.exit("usage: create_admin.py <email> <full name>")
email, name = sys.argv[1].strip(), " ".join(sys.argv[2:]).strip()

import secrets  # noqa: E402

with SessionLocal() as db:
    uid = db.execute(text("SELECT id FROM dcab.users WHERE lower(email) = lower(:e)"), {"e": email}).scalar_one_or_none()
    if uid is None:
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status, email_verified_at)
                                 VALUES (:e, :n, :h, 'super_admin', 'active', now()) RETURNING id"""),
                         {"e": email, "n": name, "h": hasher.hash(secrets.token_urlsafe(48))}).scalar_one()
        what = "created"
    else:
        db.execute(text("""UPDATE dcab.users SET role = 'super_admin', status = 'active',
                           email_verified_at = COALESCE(email_verified_at, now()) WHERE id = :id"""), {"id": uid})
        what = "promoted"
    token = new_token(db, uid, "reset_password", timedelta(hours=24))
    link = f"{SITE_URL}/reset-password?token={token}"
    queue_email(db, uid, email, "auth.admin_setup", "Your DCAB admin account",
                f"Hello {name},\n\nA super admin account was {what} for you on the DCAB website.\n"
                f"Choose your password here (the link works once, for 24 hours):\n{link}\n")
    audit(db, "auth.admin_bootstrap", f"Super admin {what} by server command", uid, "super_admin")
    db.commit()
print(f"super admin {what}: {email}")
print(f"setup link (works once, 24 hours): {link}")
