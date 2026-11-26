"""DCAB API (FastAPI). Served on api.dcaban.org via Passenger (WSGI bridge in passenger_wsgi.py)."""
import os

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from .auth import router as auth_router
from .db import engine, get_db
from .public import router as public_router
from .settings_admin import router as settings_router

ALLOWED_ORIGINS = [o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o]

app = FastAPI(
    title="DCAB API",
    version="0.4.0",
    docs_url="/docs" if os.environ.get("API_DOCS", "1") == "1" else None,
    redoc_url=None,
)


@app.middleware("http")
async def reject_foreign_origins(request: Request, call_next):
    """Cross-site request forgery guard: a browser sends Origin on every POST/PUT/PATCH/DELETE.
    If it is present it must be one of our own sites. (Requests without Origin, such as server
    to server calls, carry no browser cookies of a victim and pass.)"""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin not in ALLOWED_ORIGINS:
            return JSONResponse({"detail": "request from an unknown site"}, status_code=403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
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
app.include_router(auth_router)
app.include_router(settings_router)
