"""Database setup. Production uses the host's PostgreSQL 10 (env vars); local dev falls back to SQLite."""
import os

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

if os.environ.get("PG_DB"):
    DATABASE_URL = URL.create(
        "postgresql+psycopg",
        username=os.environ["PG_USER"],
        password=os.environ["PG_PASS"],
        host=os.environ.get("PG_HOST", "localhost"),
        port=int(os.environ.get("PG_PORT", "5432")),
        database=os.environ["PG_DB"],
    )
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=5)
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
