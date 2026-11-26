"""Admin media library (specs/backend/08_website_content.md contract 2). Content staff =
require_roles("admin", "content_editor")."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_roles
from ..db import get_db
from ..schemas.content import AltIn, MediaOut, MediaPage
from ..services import media_service

router = APIRouter(prefix="/v1/admin/media", tags=["admin media"])
staff = require_roles("admin", "content_editor")


@router.post("", status_code=201, response_model=MediaOut)
def upload(request: Request, file: UploadFile = File(...), alt_text: str | None = Form(None, max_length=300),
           user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
    return media_service.upload(db, actor=user, fileobj=file.file, filename=file.filename, alt_text=alt_text,
                                ip=client_ip(request))


@router.get("", response_model=MediaPage, dependencies=[Depends(staff)])
def list_media(kind: Literal["image", "video", "pdf"] | None = None, status: Literal["active", "archived"] | None = None,
               q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1, le=100000),
               limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    items, total = media_service.admin_list(db, kind=kind, status=status, q=q or None, page=page, limit=limit)
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.patch("/{media_id}", response_model=MediaOut)
def set_alt(media_id: UUID, body: AltIn, request: Request, user: CurrentUser = Depends(staff),
            db: Session = Depends(get_db)):
    return media_service.set_alt(db, actor=user, media_id=media_id, alt_text=body.alt_text, ip=client_ip(request))


@router.post("/{media_id}/archive", response_model=MediaOut)
def archive(media_id: UUID, request: Request, force: bool = False, user: CurrentUser = Depends(staff),
            db: Session = Depends(get_db)):
    return media_service.archive(db, actor=user, media_id=media_id, force=force, ip=client_ip(request))
