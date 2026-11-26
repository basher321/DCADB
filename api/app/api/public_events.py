"""Public events, training and certificate check (specs/backend/07_events_training.md contract 1),
plus event registration (contract 2), which guests may use for free public events. Public reads use
event_public_v, course_public_v and certificate_verification_v only."""
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import ratelimit, storage
from ..core.auth import api_base, CurrentUser, client_ip, optional_user
from ..core.errors import AppError
from ..db import get_db
from ..schemas.certificates import CertificateVerifyOut
from ..schemas.events import EventDetail, EventKind, EventOut, EventPage, RegisterIn, RegisterOut
from ..schemas.training import CourseDetail, CoursePage
from ..services import certificate_service, event_service, registration_service, training_service

router = APIRouter(prefix="/v1", tags=["public events"])
VERIFY_RE = re.compile(r"^[A-Z2-7]{16}$")


def _limit(request: Request) -> None:
    ratelimit.hit("public", client_ip(request), 60, 60)


def _base(request: Request) -> str:
    return api_base(request)


@router.get("/events", response_model=EventPage)
def events(request: Request, when: Literal["upcoming", "past"] = "upcoming", kind: EventKind | None = None,
           page: int = Query(1, ge=1, le=10000), limit: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    _limit(request)
    rows, total = event_service.public_list(db, when=when, kind=kind, page=page, limit=limit)
    return {"items": [event_service.event_out(r, _base(request)) for r in rows], "page": page, "limit": limit,
            "total": total}


@router.get("/events/featured", response_model=list[EventOut])
def featured(request: Request, db: Session = Depends(get_db)):
    _limit(request)
    return [event_service.event_out(r, _base(request)) for r in event_service.featured(db)]


@router.get("/events/{slug}", response_model=EventDetail)
def event(slug: str, request: Request, db: Session = Depends(get_db)):
    _limit(request)
    return event_service.event_out(event_service.public_by_slug(db, slug), _base(request), detail=True)


@router.post("/events/{slug}/register", status_code=201, response_model=RegisterOut)
def register(slug: str, body: RegisterIn, request: Request, user: CurrentUser | None = Depends(optional_user),
             db: Session = Depends(get_db)):
    ratelimit.hit("register-event", client_ip(request), 20, 600)
    return registration_service.register(db, slug=slug, user=user, body=body, ip=client_ip(request))


@router.get("/training", response_model=CoursePage)
def courses(request: Request, when: Literal["upcoming", "past"] = "upcoming", page: int = Query(1, ge=1, le=10000),
            limit: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    _limit(request)
    rows, total = training_service.public_list(db, when=when, page=page, limit=limit)
    return {"items": [training_service.course_out(r, _base(request)) for r in rows], "page": page, "limit": limit,
            "total": total}


@router.get("/training/{slug}", response_model=CourseDetail)
def course(slug: str, request: Request, db: Session = Depends(get_db)):
    _limit(request)
    return training_service.course_out(training_service.public_by_slug(db, slug), _base(request), detail=True)


def _cover(db: Session, view: str, row_id, request: Request):
    _limit(request)
    key = db.execute(text(f"SELECT cover_storage_key FROM dcab.{view} WHERE id = :i"),
                     {"i": str(row_id)}).scalar_one_or_none()
    not_found = AppError("not_found", "No such image.", 404)
    if not key:
        raise not_found
    try:
        path = storage.path_for(key)
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    return FileResponse(path, media_type="image/png" if key.endswith(".png") else "image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"})


@router.get("/files/event-covers/{event_id}")
def event_cover(event_id: UUID, request: Request, db: Session = Depends(get_db)):
    return _cover(db, "event_public_v", event_id, request)


@router.get("/files/course-covers/{course_id}")
def course_cover(course_id: UUID, request: Request, db: Session = Depends(get_db)):
    return _cover(db, "course_public_v", course_id, request)


@router.get("/certificates/verify/{verify_code}", response_model=CertificateVerifyOut)
def verify_certificate(verify_code: str, request: Request, db: Session = Depends(get_db)):
    not_found = AppError("not_found", "This certificate could not be verified.", 404)
    if not VERIFY_RE.fullmatch(verify_code):
        raise not_found
    _limit(request)
    row = certificate_service.verify(db, verify_code)
    if row is None:
        raise not_found
    return {**row, "checked_at": datetime.now(timezone.utc)}
