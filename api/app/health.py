"""Health checks (specs/api/04_foundation.md). /api/health never touches the database."""
import logging
import os

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from .core.errors import error_response
from .db import engine, get_db

router = APIRouter(tags=["health"])
log = logging.getLogger("dcab.health")


@router.get("/api/health")
def health():
    return {"status": "ok", "env": os.environ.get("DCAB_ENV", "production")}


@router.get("/api/health/db")
def health_db(db: Session = Depends(get_db)):
    try:
        latest = db.execute(text("SELECT max(filename) FROM dcab_meta.schema_migrations")).scalar_one()
    except Exception:
        log.exception("database health check failed")
        return error_response(503, "database_unavailable", "The database is not reachable right now.")
    return {"status": "ok", "database": "ok", "latest_migration": latest}


@router.get("/v1/health")
def health_v1(db: Session = Depends(get_db)):
    """Kept for existing monitors: database version check."""
    if engine.dialect.name == "postgresql":
        version = db.execute(text("select version()")).scalar_one().split(",")[0]
    else:
        db.execute(text("select 1"))
        version = engine.dialect.name
    return {"status": "ok", "db": version}
