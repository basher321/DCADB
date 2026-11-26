"""Server commands (specs/backend/02_auth.md).

    python -m app.cli create-super-admin --email <email> --name "<full name>"

Run by the owner in a terminal, never by a script or by Claude Code: it refuses when stdin is
not a terminal. The password is typed twice without echo, checked against the password rules,
and stored only as an argon2id hash. Refuses if any super_admin already exists.
"""
import argparse
import getpass
import os
import pathlib
import sys

ENV_FILE = pathlib.Path(os.path.expanduser("~/.dcab_api.env"))  # written by tools/deploy_api.py --env


def _load_server_env() -> None:
    """Outside the web app the settings come from ~/.dcab_api.env (values are never printed)."""
    if os.environ.get("PG_DB") or not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def create_super_admin(email: str, name: str) -> int:
    if not sys.stdin.isatty():
        print("refused: create-super-admin must be run by a person in a terminal (stdin is not a terminal)",
              file=sys.stderr)
        return 2

    from .core.security import check_password_rules, hash_password, normalise_email

    try:
        email = normalise_email(email)
    except ValueError:
        print("refused: that is not a valid email address", file=sys.stderr)
        return 2
    name = " ".join((name or "").split())
    if not 2 <= len(name) <= 120:
        print("refused: the name must be 2 to 120 characters", file=sys.stderr)
        return 2

    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Password again: "):
        print("refused: the two passwords are different", file=sys.stderr)
        return 2
    try:
        check_password_rules(password, email)
    except Exception as e:  # AppError weak_password
        print(f"refused: {getattr(e, 'message', 'the password does not meet the rules')}", file=sys.stderr)
        return 2
    password_hash = hash_password(password)
    del password

    _load_server_env()
    from sqlalchemy import text

    from .db import SessionLocal
    from .services.audit import write_audit

    with SessionLocal() as db:
        db.execute(text("LOCK TABLE dcab.users IN SHARE ROW EXCLUSIVE MODE"))
        if db.execute(text("SELECT 1 FROM dcab.users WHERE role = 'super_admin' LIMIT 1")).first():
            print("refused: a super admin already exists", file=sys.stderr)
            return 3
        if db.execute(text("SELECT 1 FROM dcab.users WHERE lower(email) = lower(:e)"), {"e": email}).first():
            print("refused: an account with this email already exists", file=sys.stderr)
            return 3
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status,
                                                         email_verified_at)
                                 VALUES (:e, :n, :h, 'super_admin', 'active', now()) RETURNING id"""),
                         {"e": email, "n": name, "h": password_hash}).scalar_one()
        write_audit(db, "user.super_admin_created", "First super admin created by server command",
                    None, None, None, entity_id=uid)
        db.commit()
    print(f"Super admin created: {email}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-super-admin", help="create the first super admin (asks for the password)")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    if args.command == "create-super-admin":
        return create_super_admin(args.email, args.name)
    return 2


if __name__ == "__main__":
    sys.exit(main())
