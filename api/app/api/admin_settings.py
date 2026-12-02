"""Admin site settings (specs/backend/09_notifications_messages.md contract 6; host adaptation: the
path /v1/admin/settings is the integration settings page from BE-03, so these live at
/v1/admin/site-settings). Admin only."""
from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_permission
from ..db import get_db
from ..schemas.settings import RevisionOut, SettingIn, SettingOut, SettingRow
from ..services import settings_service as svc

router = APIRouter(prefix="/v1/admin/site-settings", tags=["admin settings"])
admin = require_permission("site_settings")
KEY = Path(pattern=r"^[a-z][a-z0-9_.]{1,60}$")


@router.get("", response_model=list[SettingRow], dependencies=[Depends(admin)])
def all_settings(db: Session = Depends(get_db)):
    return [dict(r) for r in svc.all_settings(db)]


@router.put("/{key}", response_model=SettingOut)
def put_setting(body: SettingIn, request: Request, key: str = KEY, user: CurrentUser = Depends(admin),
                db: Session = Depends(get_db)):
    return svc.put(db, actor=user, key=key, value=body.value, ip=client_ip(request))


@router.get("/{key}/revisions", response_model=list[RevisionOut], dependencies=[Depends(admin)])
def revisions(key: str = KEY, db: Session = Depends(get_db)):
    return [dict(r) for r in svc.revisions(db, key)]
