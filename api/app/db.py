"""Database setup (specs/api/04_foundation.md).

Production uses the host's PostgreSQL 10 as the app role. Every new pooled connection sets
timezone UTC, statement_timeout 15s, application_name dcab-api and search_path dcab, then is
CHECKED: current_database() must be DCAB_EXPECTED_DB, current_user DCAB_APP_ROLE (the app
role, dcenter_app) and current_schema() dcab - otherwise the connection is refused and
nothing runs. Local development without PG_DB falls back to SQLite (no business routes work).
"""
import logging
import os

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

log = logging.getLogger("dcab.db")


class WrongDatabase(RuntimeError):
    pass


def check_identity(found: tuple[str, str, str], expected_db: str, expected_user: str) -> None:
    """Raise WrongDatabase unless (database, user, schema) is exactly what this app may use."""
    db, user, schema = found
    problems = []
    if db != expected_db:
        problems.append("database")
    if user != expected_user:
        problems.append("user")
    if schema != "dcab":
        problems.append("schema")
    if problems:
        # names only, never the connection string
        raise WrongDatabase(f"refusing to use this database connection: unexpected {', '.join(problems)} "
                            f"(connected to {db!r} as {user!r}, schema {schema!r})")


if os.environ.get("PG_DB"):
    missing = [v for v in ("PG_USER", "PG_PASS") if not os.environ.get(v)]
    if missing:
        raise RuntimeError(f"missing required setting: {', '.join(missing)}")
    EXPECTED_DB = os.environ.get("DCAB_EXPECTED_DB") or os.environ["PG_DB"]
    EXPECTED_USER = os.environ.get("DCAB_APP_ROLE") or os.environ["PG_USER"]
    DATABASE_URL = URL.create(
        "postgresql+psycopg",
        username=os.environ["PG_USER"],
        password=os.environ["PG_PASS"],
        host=os.environ.get("PG_HOST", "localhost"),
        port=int(os.environ.get("PG_PORT", "5432")),
        database=os.environ["PG_DB"],
    )
    engine = create_engine(
        DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=5, hide_parameters=True,
        connect_args={"options": "-c timezone=UTC -c statement_timeout=15s -c search_path=dcab",
                      "application_name": "dcab-api"},
    )

    @event.listens_for(engine, "connect")
    def _check_new_connection(dbapi_conn, _record):
        with dbapi_conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user, current_schema()")
            found = cur.fetchone()
        dbapi_conn.commit()
        try:
            check_identity(tuple(found), EXPECTED_DB, EXPECTED_USER)
        except WrongDatabase:
            log.error("database identity check failed", extra={"database": found[0], "user": found[1]})
            dbapi_conn.close()
            raise
else:
    engine = create_engine("sqlite:///./dev.sqlite3", connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
