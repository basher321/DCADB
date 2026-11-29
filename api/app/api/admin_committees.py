"""Admin committees and leadership (specs/backend/08_website_content.md contract 8). Content staff."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_roles
from ..db import get_db
from ..schemas.committees import (CommitteeAdmin, CommitteeCreate, CommitteeFields, CommitteeOrderIn, DissolveIn,
                                  EndIn, PersonAdmin, PersonCreate, PersonFields, PlaceholderPositions)
from ..services import committee_service as svc
from ..services import settings_service

router = APIRouter(prefix="/v1/admin", tags=["admin committees"])
Staff = Depends(require_roles("admin", "content_editor"))


@router.post("/committees", status_code=201, response_model=CommitteeAdmin)
def create(body: CommitteeCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.create(db, actor=user, fields=body.model_dump(exclude_unset=True))


@router.get("/committees", response_model=list[CommitteeAdmin], dependencies=[Staff])
def list_committees(status: Literal["active", "dissolved"] | None = None,
                    kind: Literal["central", "sub", "divisional"] | None = None, db: Session = Depends(get_db)):
    active = None if status is None else status == "active"
    return [dict(r) for r in svc.admin_list(db, active=active, kind=kind)]


@router.get("/committees/{committee_id}", response_model=CommitteeAdmin, dependencies=[Staff])
def detail(committee_id: UUID, db: Session = Depends(get_db)):
    return svc.get(db, committee_id, with_members=True)


@router.patch("/committees/{committee_id}", response_model=CommitteeAdmin)
def update(committee_id: UUID, body: CommitteeFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.update(db, actor=user, committee_id=committee_id, fields=body.model_dump(exclude_unset=True))


@router.post("/committees/{committee_id}/dissolve", response_model=CommitteeAdmin)
def dissolve(committee_id: UUID, body: DissolveIn, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.dissolve(db, actor=user, committee_id=committee_id, dissolved_on=body.dissolved_on)


@router.patch("/committees/{committee_id}/order", response_model=CommitteeAdmin)
def order(committee_id: UUID, body: CommitteeOrderIn, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.order(db, actor=user, committee_id=committee_id, position=body.position, ids=body.ids)


@router.post("/committees/{committee_id}/members", status_code=201, response_model=PersonAdmin)
def add_member(committee_id: UUID, body: PersonCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.add_person(db, actor=user, committee_id=committee_id, fields=body.model_dump(exclude_unset=True))


@router.patch("/committee-members/{person_id}", response_model=PersonAdmin)
def update_member(person_id: UUID, body: PersonFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    fields = body.model_dump(exclude_unset=True)
    fields.pop("member_no", None)
    return svc.update_person(db, actor=user, person_id=person_id, fields=fields)


@router.post("/committee-members/{person_id}/photo", response_model=PersonAdmin)
def photo(person_id: UUID, file: UploadFile = File(...), user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.set_photo(db, actor=user, person_id=person_id, fileobj=file.file)


@router.post("/committee-members/{person_id}/end", response_model=PersonAdmin)
def end(person_id: UUID, body: EndIn, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return svc.end_person(db, actor=user, person_id=person_id, ended_on=body.ended_on)


# BE-13 (specs/backend/13_leadership_placeholders.md): positions whose empty card the Leadership page shows.
PLACEHOLDER_KEY = "leadership.placeholder_positions"


@router.get("/leadership/placeholder-positions", response_model=PlaceholderPositions, dependencies=[Staff])
def placeholder_positions(db: Session = Depends(get_db)):
    v = db.execute(text("SELECT value FROM dcab.site_settings WHERE key = :k"), {"k": PLACEHOLDER_KEY}).scalar_one_or_none()
    return {"positions": v or []}


@router.put("/leadership/placeholder-positions", response_model=PlaceholderPositions)
def set_placeholder_positions(body: PlaceholderPositions, request: Request, user: CurrentUser = Staff,
                              db: Session = Depends(get_db)):
    saved = settings_service.put(db, actor=user, key=PLACEHOLDER_KEY, value=list(body.positions), ip=client_ip(request))
    return {"positions": saved["value"]}
