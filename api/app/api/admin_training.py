"""Admin training (specs/backend/07_events_training.md contract 6). Event staff =
require_roles("admin", "content_editor")."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy.orm import Session

from ..core.auth import api_base, CurrentUser, client_ip, require_roles
from ..db import get_db
from ..schemas.training import AdminCourse, AdminEnrolment, CompleteIn, CourseCreate, CourseFields, NoteIn
from ..services import event_service, training_service

router = APIRouter(prefix="/v1/admin", tags=["admin training"])
staff = require_roles("admin", "content_editor")


def _one(db, course_id, request: Request):
    return training_service.admin_out(training_service.get_admin(db, course_id), api_base(request))


@router.post("/training", status_code=201, response_model=AdminCourse)
def create_course(body: CourseCreate, request: Request, user: CurrentUser = Depends(staff),
                  db: Session = Depends(get_db)):
    cid = training_service.create(db, actor=user, fields=body.model_dump(exclude_unset=True), ip=client_ip(request))
    return _one(db, cid, request)


@router.patch("/training/{course_id}", response_model=AdminCourse)
def update_course(course_id: UUID, body: CourseFields, request: Request, user: CurrentUser = Depends(staff),
                  db: Session = Depends(get_db)):
    training_service.update(db, actor=user, course_id=course_id, fields=body.model_dump(exclude_unset=True),
                            ip=client_ip(request))
    return _one(db, course_id, request)


@router.post("/training/{course_id}/cover", response_model=AdminCourse)
def course_cover(course_id: UUID, request: Request, file: UploadFile = File(...), user: CurrentUser = Depends(staff),
                 db: Session = Depends(get_db)):
    event_service.set_cover(db, actor=user, event_id=course_id, fileobj=file.file, ip=client_ip(request),
                            table="training_courses", folder="course-covers", entity="training_course")
    return _one(db, course_id, request)


def _status_route(action: Literal["publish", "complete"]):
    def handler(course_id: UUID, request: Request, user: CurrentUser = Depends(staff), db: Session = Depends(get_db)):
        training_service.set_status(db, actor=user, course_id=course_id, action=action, ip=client_ip(request))
        return _one(db, course_id, request)
    handler.__name__ = f"{action}_course"
    return handler


for _a in ("publish", "complete"):
    router.add_api_route(f"/training/{{course_id}}/{_a}", _status_route(_a), methods=["POST"],
                         response_model=AdminCourse)


@router.get("/training", response_model=list[AdminCourse], dependencies=[Depends(staff)])
def list_courses(request: Request, status: Literal["draft", "published", "cancelled", "completed"] | None = None,
                 q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1, le=100000),
                 limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    rows, _ = training_service.admin_list(db, status=status, q=q or None, page=page, limit=limit)
    return [training_service.admin_out(r, api_base(request)) for r in rows]


@router.get("/training/{course_id}/enrolments", response_model=list[AdminEnrolment], dependencies=[Depends(staff)])
def course_enrolments(course_id: UUID, db: Session = Depends(get_db)):
    return [dict(r) for r in training_service.enrolments(db, course_id)]


@router.post("/enrolments/{enrolment_id}/complete")
def complete(enrolment_id: UUID, body: CompleteIn, request: Request, user: CurrentUser = Depends(staff),
             db: Session = Depends(get_db)):
    cert = training_service.complete(db, actor=user, enrolment_id=enrolment_id, points=body.cpd_points_awarded,
                                     ip=client_ip(request))
    return {"status": "completed", "certificate_no": cert["certificate_no"]}


@router.post("/enrolments/{enrolment_id}/fail")
def fail(enrolment_id: UUID, body: NoteIn, request: Request, user: CurrentUser = Depends(staff),
         db: Session = Depends(get_db)):
    training_service.fail(db, actor=user, enrolment_id=enrolment_id, note=body.note, ip=client_ip(request))
    return {"status": "failed"}
