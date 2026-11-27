"""Public site settings (specs/backend/09_notifications_messages.md contract 6)."""
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..core import ratelimit
from ..core.auth import client_ip
from ..db import get_db
from ..services import settings_service

router = APIRouter(prefix="/v1/settings", tags=["settings"])


@router.get("/public")
def public(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    ratelimit.hit("content", client_ip(request), 120, 60)
    response.headers["Cache-Control"] = "public, max-age=60"
    return settings_service.public(db)
