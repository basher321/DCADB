"""Public leadership and committees (specs/backend/08_website_content.md contract 8). Reads
leadership_v and committee_public_v; photos only for current members of active committees."""
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..core import ratelimit, storage
from ..core.auth import client_ip
from ..core.errors import AppError
from ..db import get_db
from ..schemas.committees import CommitteePublic, CommitteePublicDetail, LeaderPublic
from ..services import committee_service
from .public_content import public

router = APIRouter(prefix="/v1", tags=["public committees"])


@router.get("/leadership", response_model=list[LeaderPublic], dependencies=[Depends(public)])
def leadership(db: Session = Depends(get_db)):
    return committee_service.leadership(db)


@router.get("/committees", response_model=list[CommitteePublic], dependencies=[Depends(public)])
def committees(db: Session = Depends(get_db)):
    return committee_service.public_committees(db)


@router.get("/committees/{slug}", response_model=CommitteePublicDetail, dependencies=[Depends(public)])
def committee(slug: str, db: Session = Depends(get_db)):
    return committee_service.public_committee(db, slug)


@router.get("/files/committee-photos/{person_id}")
def committee_photo(person_id: UUID, request: Request, db: Session = Depends(get_db)):
    ratelimit.hit("media", client_ip(request), 600, 60)
    key = committee_service.public_photo_key(db, person_id)
    not_found = AppError("not_found", "No such photo.", 404)
    if not key:
        raise not_found
    try:
        path = storage.path_for(key)
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    media = {"png": "image/png", "webp": "image/webp"}.get(key.rsplit(".", 1)[-1], "image/jpeg")
    return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=31536000, immutable",
                                                         "X-Content-Type-Options": "nosniff"})
