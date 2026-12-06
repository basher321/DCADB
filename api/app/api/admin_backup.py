"""Settings > Backup (specs/backend/22_manual_backup.md). Admin and super admin."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_roles
from ..db import get_db
from ..services import backup_service

router = APIRouter(prefix="/v1/admin/backup", tags=["admin backup"])


class BackupOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    database_file: str
    database_bytes: int
    files_folder: str
    files_copied: int


@router.post("", response_model=BackupOut)
def make_backup(request: Request, user: CurrentUser = Depends(require_roles("admin")),
                db: Session = Depends(get_db)):
    return backup_service.make_backup(db, actor=user, ip=client_ip(request))
