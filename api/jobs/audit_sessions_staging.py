"""QA audit helper (staging only): one test account per role with a one-day session.

usage (cPanel runner): audit_sessions_staging.py
Accounts are audit-<role>@test.invalid ("Audit Tester <role>"); mail to that domain is never sent.
Prints role=<session token> lines for the audit run. Refuses unless the database is the staging one.
"""
import hashlib
import json
import os
import pathlib
import secrets

import psycopg

conf = json.loads(pathlib.Path(os.path.expanduser("~/.dcab_db.json")).read_text())
db = conf["databases"]["staging"]
role_conf = conf["roles"]["app"]
HASH = "$argon2id$v=19$m=65536,t=3,p=4$dGVzdHNhbHQ$dGVzdGhhc2g"  # placeholder: these accounts never log in by password

with psycopg.connect(dbname=db, user=role_conf["user"], password=role_conf["password"], host="localhost") as c:
    if c.execute("SELECT current_database()").fetchone()[0] != conf["databases"]["staging"]:
        raise SystemExit("refused: not the staging database")
    for role in ("member", "content_editor", "finance", "admin", "super_admin"):
        email = f"audit-{role.replace('_', '-')}@test.invalid"
        row = c.execute("SELECT id FROM dcab.users WHERE lower(email) = %s", (email,)).fetchone()
        if row:
            uid = row[0]
            c.execute("UPDATE dcab.users SET role = %s, status = 'active' WHERE id = %s", (role, uid))
        else:
            uid = c.execute("""INSERT INTO dcab.users (email, full_name, password_hash, role, status, email_verified_at)
                               VALUES (%s, %s, %s, %s, 'active', now()) RETURNING id""",
                            (email, f"Audit Tester {role}", HASH, role)).fetchone()[0]
        token = secrets.token_urlsafe(32)
        c.execute("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at, last_seen_at)
                     VALUES (%s, %s, now() + interval '1 day', now())""",
                  (uid, hashlib.sha256(token.encode()).hexdigest()))
        print(f"{role}={token}")
