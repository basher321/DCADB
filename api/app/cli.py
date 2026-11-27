"""Server commands (specs/backend/02_auth.md).

    python -m app.cli create-super-admin --email <email> --name "<full name>"

Run by the owner in a terminal, never by a script or by Claude Code: it refuses when stdin is
not a terminal. The password is typed twice without echo, checked against the password rules,
and stored only as an argon2id hash. Refuses if any super_admin already exists.

    python -m app.cli promote-first-super-admin --email <email>

Host adaptation (this cPanel host has no terminal): the owner first registers on the website
with their own password, which only their browser ever sees; this command then makes that one
account the first super admin (active, email verified). It asks for no password, so it may be
run through the cPanel runner (api/jobs/promote_first_super_admin.py). Refuses if any
super_admin already exists.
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


class Refused(Exception):
    pass


def promote_first_super_admin(db, email: str) -> None:
    """Make an existing, not archived or suspended account the first super admin. The caller
    commits. Raises Refused with a plain reason."""
    from sqlalchemy import text

    from .services.audit import write_audit

    db.execute(text("LOCK TABLE dcab.users IN SHARE ROW EXCLUSIVE MODE"))
    if db.execute(text("SELECT 1 FROM dcab.users WHERE role = 'super_admin' LIMIT 1")).first():
        raise Refused("a super admin already exists")
    u = db.execute(text("SELECT id, role, status FROM dcab.users WHERE lower(email) = lower(:e)"),
                   {"e": (email or "").strip()}).mappings().first()
    if u is None:
        raise Refused("no account uses this email; register on the website first")
    if u["status"] not in ("pending_verification", "active"):
        raise Refused(f"the account is {u['status']}")
    db.execute(text("""UPDATE dcab.users SET role = 'super_admin', status = 'active',
                       email_verified_at = COALESCE(email_verified_at, now()),
                       failed_login_count = 0, locked_until = NULL WHERE id = :id"""), {"id": u["id"]})
    write_audit(db, "user.super_admin_created", "First super admin made from a registered account by server command",
                None, None, None, details={"from_role": u["role"], "from_status": u["status"]}, entity_id=u["id"])


def run_promote(email: str) -> int:
    _load_server_env()
    from .db import SessionLocal

    with SessionLocal() as db:
        try:
            promote_first_super_admin(db, email)
        except Refused as e:
            db.rollback()
            print(f"refused: {e}", file=sys.stderr)
            return 3
        db.commit()
    print(f"Super admin created: {email.strip()}")
    return 0


def run_job(name: str, day: str | None) -> int:
    """BE-05 daily jobs: expire-members, queue-renewal-reminders. Refuses unless the connected
    database is DCAB_EXPECTED_DB (the connection guard in app.db checks it as well)."""
    from datetime import date

    _load_server_env()
    from sqlalchemy import text

    from .core.numbers import dhaka_today
    from .db import SessionLocal
    from .services import membership_jobs, payment_service

    try:
        today = date.fromisoformat(day) if day else dhaka_today()
    except ValueError:
        print("refused: --date must be YYYY-MM-DD", file=sys.stderr)
        return 2
    expected = os.environ.get("DCAB_EXPECTED_DB")
    with SessionLocal() as db:
        current = db.execute(text("SELECT current_database()")).scalar_one()
        if not expected or current != expected:
            print("refused: the connected database is not DCAB_EXPECTED_DB", file=sys.stderr)
            return 3
        if name == "cancel-unpaid-registrations":
            from .services import registration_service, training_service  # noqa: F401 (fulfilment registry)
            c = registration_service.cancel_unpaid(db)
            print(f"unpaid places released in {current}: registrations {c['registrations']}, "
                  f"enrolments {c['enrolments']}")
            return 0
        if name == "cancel-stale-payments":
            print(f"unfinished online payments cancelled in {current}: {payment_service.cancel_stale(db)}")
            return 0
        if name == "reconcile-payments":
            c = payment_service.reconcile(db)
            print(f"reconcile in {current}: posted {c['posted']}, still pending {c['pending']}, failed {c['failed']}")
            return 0
        if name == "expire-members":
            count = membership_jobs.expire_members(db, today)
            label = "members expired"
        else:
            count = membership_jobs.queue_renewal_reminders(db, today)
            label = "renewal reminders queued"
        db.commit()
    print(f"{label} on {today} in {current}: {count}")
    return 0


DAILY_JOBS = ("expire-members", "queue-renewal-reminders", "cancel-unpaid-registrations", "cancel-stale-payments",
              "reconcile-payments")


def _job_functions():
    from .services import membership_jobs, payment_service, registration_service, training_service  # noqa: F401
    return {
        "expire-members": lambda db, day: membership_jobs.expire_members(db, day),
        "queue-renewal-reminders": lambda db, day: membership_jobs.queue_renewal_reminders(db, day),
        "cancel-unpaid-registrations": lambda db, day: registration_service.cancel_unpaid(db),
        "cancel-stale-payments": lambda db, day: payment_service.cancel_stale(db),
        "reconcile-payments": lambda db, day: payment_service.reconcile(db),
    }


def daily_jobs(db, day, jobs: dict | None = None) -> list[tuple[str, bool, str]]:
    """BE-09 run-daily-jobs: each job in its own transaction; a failing job is logged and the rest
    still run. Returns [(name, ok, result)]."""
    import logging
    jobs = jobs or _job_functions()
    results = []
    for name in DAILY_JOBS:
        try:
            out = jobs[name](db, day)
            db.commit()
            results.append((name, True, str(out)))
        except Exception as e:
            db.rollback()
            logging.getLogger("dcab.jobs").exception(f"daily job {name} failed")
            results.append((name, False, f"{type(e).__name__}: {str(e)[:200]}"))
    return results


def _connected_db(SessionLocal):
    from sqlalchemy import text
    db = SessionLocal()
    current = db.execute(text("SELECT current_database()")).scalar_one()
    if current != os.environ.get("DCAB_EXPECTED_DB"):
        db.close()
        print("refused: the connected database is not DCAB_EXPECTED_DB", file=sys.stderr)
        return None, current
    return db, current


def run_daily(day: str | None) -> int:
    from datetime import date

    _load_server_env()
    from .core.numbers import dhaka_today
    from .db import SessionLocal

    try:
        today = date.fromisoformat(day) if day else dhaka_today()
    except ValueError:
        print("refused: --date must be YYYY-MM-DD", file=sys.stderr)
        return 2
    db, current = _connected_db(SessionLocal)
    if db is None:
        return 3
    with db:
        results = daily_jobs(db, today)
    for name, ok, out in results:
        print(f"{name}: {'ok' if ok else 'FAILED'} {out}")
    return 0 if all(ok for _, ok, _ in results) else 1


def send_outbox(once: bool) -> int:
    import signal
    import time

    _load_server_env()
    from .core import config
    from .db import SessionLocal
    from .services import outbox_sender

    config.check_messaging()
    stop = {"now": False}

    def _stop(*_):
        stop["now"] = True  # finish the current message, then stop
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    db, current = _connected_db(SessionLocal)
    if db is None:
        return 3
    with db:
        while True:
            c = outbox_sender.run_once(db)
            print(f"send-outbox in {current}: sent {c['sent']}, failed {c['failed']}, cancelled {c['cancelled']}, "
                  f"left queued {c['left_queued']}" + (f" ({c['stopped']})" if c["stopped"] else ""), flush=True)
            if once or stop["now"]:
                return 0
            for _ in range(15):
                if stop["now"]:
                    return 0
                time.sleep(1)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-super-admin", help="create the first super admin (asks for the password)")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p2 = sub.add_parser("promote-first-super-admin",
                        help="make an account registered on the website the first super admin")
    p2.add_argument("--email", required=True)
    jobs = ("expire-members", "queue-renewal-reminders", "cancel-stale-payments", "reconcile-payments",
            "cancel-unpaid-registrations")
    for job in jobs:
        pj = sub.add_parser(job, help=f"daily membership job: {job}")
        pj.add_argument("--date", help="YYYY-MM-DD (default: today in Asia/Dhaka)")
    pd = sub.add_parser("run-daily-jobs", help="run all daily jobs in order")
    pd.add_argument("--date", help="YYYY-MM-DD (default: today in Asia/Dhaka)")
    po = sub.add_parser("send-outbox", help="send queued emails and SMS")
    po.add_argument("--once", action="store_true", help="one round, then stop")
    args = parser.parse_args(argv)
    if args.command == "run-daily-jobs":
        return run_daily(args.date)
    if args.command == "send-outbox":
        return send_outbox(args.once)
    if args.command in jobs:
        return run_job(args.command, args.date)
    if args.command == "create-super-admin":
        return create_super_admin(args.email, args.name)
    if args.command == "promote-first-super-admin":
        return run_promote(args.email)
    return 2


if __name__ == "__main__":
    sys.exit(main())
