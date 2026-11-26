"""DCAB API (FastAPI). Served on api.dcaban.org via Passenger (WSGI bridge in passenger_wsgi.py)."""
import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import engine, get_db
from .public import router as public_router

app = FastAPI(
    title="DCAB API",
    version="0.2.0",
    docs_url="/docs" if os.environ.get("API_DOCS", "1") == "1" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/v1/health")
def health(db: Session = Depends(get_db)):
    if engine.dialect.name == "postgresql":
        version = db.execute(text("select version()")).scalar_one().split(",")[0]
    else:
        db.execute(text("select 1"))
        version = engine.dialect.name
    return {"status": "ok", "db": version}


app.include_router(public_router)
