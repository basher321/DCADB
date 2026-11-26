"""DCAB database tool. Runs ON THE SERVER (PostgreSQL only listens on localhost there).

Started from this PC by db/migrate.sh and db/tests/run_tests.sh via the cPanel
Python app runner. Credentials come from ~/.dcab_db.json (mode 600), never from
arguments, and are never printed.

  dbtool.py migrate [--live] [--dry-run]   apply db/migrations/*.sql (default: staging)
  dbtool.py test <dir>                     run SQL tests in db/tests/<dir> (staging only)
  dbtool.py seed-sample                    load db/seed/sample/*.sql into dcenter_staging only
"""
import datetime
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

import psycopg

DB_DIR = pathlib.Path(__file__).resolve().parent.parent  # .../dcab_api/db
CONF = json.loads(pathlib.Path(os.path.expanduser("~/.dcab_db.json")).read_text())
LEDGER = "dcab_meta.schema_migrations"


def connect(role, target, autocommit=False):
    """role: 'app' | 'migrator'; target: 'staging' | 'live'."""
    r = CONF["roles"][role]
    return psycopg.connect(dbname=CONF["databases"][target], user=r["user"], password=r["password"],
                           host="localhost", autocommit=autocommit, application_name=f"dcab-dbtool-{role}")


def sha256(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def migrations():
    files = sorted((DB_DIR / "migrations").glob("*.sql"))
    for f in files:
        if not re.fullmatch(r"\d{4}_[a-z0-9_]+\.sql", f.name):
            sys.exit(f"bad migration file name: {f.name}")
        raw = f.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
            sys.exit(f"{f.name}: must be LF line endings without byte-order mark")
    return files


def ledger_rows(conn):
    exists = conn.execute("select to_regclass(%s) is not null", (LEDGER,)).fetchone()[0]
    if not exists:
        return {}
    return {r[0]: r[1] for r in conn.execute(f"select filename, checksum from {LEDGER} order by filename")}


def backup(target):
    d = pathlib.Path(CONF["backup_dir"])
    d.mkdir(mode=0o700, exist_ok=True)
    db = CONF["databases"][target]
    out = d / f"{db}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.dump"
    r = CONF["roles"]["migrator"]
    env = dict(os.environ, PGPASSWORD=r["password"])
    p = subprocess.run(["pg_dump", "-h", "localhost", "-U", r["user"], "-Fc", "-f", str(out), db],
                       env=env, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"backup failed, nothing applied: {p.stderr.strip()}")
    os.chmod(out, 0o600)
    return out


def migrate(target, dry_run):
    files = migrations()
    db = CONF["databases"][target]
    with connect("migrator", target) as conn:
        done = ledger_rows(conn)
        conn.rollback()
        pending = []
        for f in files:
            if f.name in done:
                if done[f.name] != sha256(f):
                    sys.exit(f"CHECKSUM MISMATCH: {f.name} changed after it was applied. Nothing applied.")
                print(f"applied   {f.name}")
            else:
                pending.append(f)
                print(f"pending   {f.name}")
        unknown = set(done) - {f.name for f in files}
        if unknown:
            sys.exit(f"ledger has migrations not on disk: {sorted(unknown)}. Nothing applied.")
        print(f"database {db}: {len(done)} applied, {len(pending)} pending")
        if dry_run:
            print("dry run: no changes made")
            return
        if not pending:
            print(f"applied 0, already applied {len(done)}")
            return
        out = backup(target)
        print(f"backup written: {out}")
        # Bootstrap the ledger (its own schema, so 0001 can own schema dcab).
        conn.execute("create schema if not exists dcab_meta")
        conn.execute(f"""create table if not exists {LEDGER} (
            filename   text primary key,
            checksum   text not null check (checksum ~ '^[0-9a-f]{{64}}$'),
            applied_at timestamptz not null default now(),
            applied_by text not null default current_user)""")
        conn.execute("revoke all on schema dcab_meta from public")
        conn.execute("grant usage on schema dcab_meta to " + CONF["roles"]["app"]["user"])
        conn.execute(f"grant select on {LEDGER} to " + CONF["roles"]["app"]["user"])
        conn.commit()
        for f in pending:
            try:
                with conn.transaction():
                    conn.execute("set local lock_timeout = '5s'")
                    conn.execute("set local statement_timeout = '60s'")
                    conn.execute(f.read_text(encoding="ascii"))
                    conn.execute(f"insert into {LEDGER}(filename, checksum) values (%s, %s)", (f.name, sha256(f)))
            except Exception as e:
                sys.exit(f"FAILED {f.name}: {str(e).strip()}\nrolled back; backup kept at {out}")
            print(f"applied {f.name}")
        conn.commit()
        n = conn.execute(f"select count(*) from {LEDGER}").fetchone()[0]
        print(f"applied {len(pending)}, already applied {len(done)}; ledger rows: {n}")


def run_tests(rel):
    d = (DB_DIR / "tests" / rel).resolve()
    if DB_DIR / "tests" not in d.parents or not d.is_dir():
        sys.exit(f"no test directory {rel}")
    files = sorted(d.glob("t*.sql"))
    if not files:
        sys.exit(f"no tests in {rel}")
    for f in files:
        first = f.read_text(encoding="ascii").splitlines()[0].strip()
        m = re.fullmatch(r"-- run_as: (app|migrator)", first)
        if not m:
            sys.exit(f"FAIL {rel}/{f.name}: first line must be '-- run_as: app' or '-- run_as: migrator'")
        notices = []
        # Tests only ever run against staging.
        conn = connect(m.group(1), "staging", autocommit=True)
        conn.add_notice_handler(lambda d: notices.append(d.message_primary))
        try:
            conn.execute(f.read_text(encoding="ascii"))
        except Exception as e:
            for n in notices:
                print("  " + n)
            sys.exit(f"FAIL {rel}/{f.name}: {str(e).strip()}")
        finally:
            conn.close()
        oks = [n for n in notices if n.startswith("OK")]
        if not oks:
            sys.exit(f"FAIL {rel}/{f.name}: finished without printing an OK line")
        for n in oks:
            print(n)
    print(f"PASSED {rel}: {len(files)} of {len(files)}")


SAMPLE_DB = "dcenter_staging"  # the only database sample data may ever go into
SAMPLE_LEDGER = "dcab_meta.sample_loads"


def total_rows(conn):
    tables = [r[0] for r in conn.execute(
        "select c.relname from pg_class c where c.relnamespace = 'dcab'::regnamespace and c.relkind = 'r'")]
    q = " + ".join(f'(select count(*) from dcab."{t}")' for t in tables)
    return conn.execute(f"select {q}").fetchone()[0]


def seed_sample():
    """Load db/seed/sample/*.sql (specs/db/09_seed_and_scale.md). INSERT-only files, staging only.
    Exit 2: not the staging database. Exit 3: migrations pending, or every sample file already loaded.
    A file that fails rolls back alone; already loaded files are recorded and skipped on the next run."""
    if CONF["databases"]["staging"] != SAMPLE_DB or CONF["databases"]["live"] == SAMPLE_DB:
        print(f"refused: staging database is not configured as {SAMPLE_DB}", file=sys.stderr)
        sys.exit(2)
    files = sorted((DB_DIR / "seed" / "sample").glob("[0-9][0-9]_*.sql"))
    if not files:
        sys.exit("no sample files in db/seed/sample")
    with connect("migrator", "staging") as conn:
        db = conn.execute("select current_database()").fetchone()[0]
        if db != SAMPLE_DB:
            print(f"refused: connected to {db}, sample data goes only into {SAMPLE_DB}", file=sys.stderr)
            sys.exit(2)
        done = ledger_rows(conn)
        pending = [f.name for f in migrations() if f.name not in done]
        if pending:
            print(f"refused: migrations pending: {pending}", file=sys.stderr)
            sys.exit(3)
        conn.execute(f"""create table if not exists {SAMPLE_LEDGER} (
            filename text primary key, checksum text not null, rows_added bigint not null,
            seconds integer not null, loaded_at timestamptz not null default now())""")
        conn.commit()
        loaded = {r[0] for r in conn.execute(f"select filename from {SAMPLE_LEDGER}")}
        if not loaded and conn.execute(
                "select exists (select 1 from dcab.users where email like '%@example.test')").fetchone()[0]:
            print("refused: sample users exist but no sample file is recorded", file=sys.stderr)
            sys.exit(3)
        todo = [f for f in files if f.name not in loaded]
        conn.rollback()
        if not todo:
            print(f"sample data already loaded ({len(loaded)} files); nothing added")
            sys.exit(3)
        out = backup("staging")
        print(f"backup written: {out}")
        for f in todo:
            t0 = datetime.datetime.now()
            before = total_rows(conn)
            try:
                with conn.transaction():
                    conn.execute("set local statement_timeout = '900s'")
                    conn.execute("set local lock_timeout = '5s'")
                    conn.execute(f.read_text(encoding="ascii"))
                    added = total_rows(conn) - before
                    secs = int((datetime.datetime.now() - t0).total_seconds())
                    conn.execute(f"insert into {SAMPLE_LEDGER} (filename, checksum, rows_added, seconds) "
                                 "values (%s, %s, %s, %s)", (f.name, sha256(f), added, secs))
            except Exception as e:
                sys.exit(f"FAILED {f.name}: {str(e).strip()}\nthis file rolled back; earlier files stay loaded")
            conn.commit()
            print(f"loaded {f.name}: +{added} rows in {secs}s")
        print(f"sample data complete: {total_rows(conn)} rows in schema dcab")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["seed-sample"]:
        seed_sample()
        sys.exit(0)
    if a[:1] == ["migrate"]:
        migrate("live" if "--live" in a else "staging", "--dry-run" in a)
    elif a[:1] == ["test"] and len(a) == 2:
        run_tests(a[1].strip("/").removeprefix("db/tests/"))
    elif a[:1] == ["sql"] and len(a) == 3:  # read-only query as the app role: sql <staging|live> <base64 query>
        import base64
        with connect("app", a[1], autocommit=True) as c:
            c.execute("set default_transaction_read_only = on")
            for row in c.execute(base64.b64decode(a[2]).decode()):
                print(*row)
    else:
        sys.exit(__doc__)
