"""Admin dashboard (specs/backend/10_reports_assistant.md contract 1). Any staff role; each person sees only
the sections their permission areas allow (BE-18; absent, not empty). Cached 60 seconds per set of sections."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..core import cache
from ..core.auth import CurrentUser, require_roles
from ..core.numbers import dhaka_today
from ..db import get_db
from ..schemas.reports import Dashboard
from ..services import dashboard_service

router = APIRouter(prefix="/v1/admin", tags=["admin dashboard"])
staff = require_roles("admin", "finance", "content_editor")


@router.get("/dashboard", response_model=Dashboard, response_model_exclude_unset=True)
def dashboard(user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    today = dhaka_today()
    allowed = dashboard_service.sections(user.permissions)
    return cache.get_or_set(("dashboard", allowed, today), 60,
                            lambda: dashboard_service.build(db, allowed, today))
