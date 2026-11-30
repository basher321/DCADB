"""Applicant routes /v1/applications (specs/backend/04_applications.md). require_user (signed in,
account active). Another person's application id answers 404."""
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_user
from ..db import get_db
from ..schemas.applications import (ApplicationIn, ApplicationOut, ApplicationPatch, DocKind, DocumentOut,
                                    EligibilityOut)
from ..services import application_service as svc

router = APIRouter(prefix="/v1/applications", tags=["applications"])


def _out(db, row):
    return svc.application_out(db, row)


@router.post("", status_code=201, response_model=ApplicationOut)
def create(body: ApplicationIn, request: Request, user: CurrentUser = Depends(require_user),
           db: Session = Depends(get_db)):
    return _out(db, svc.create(db, user=user, fields=body.model_dump(exclude_unset=True), ip=client_ip(request)))


@router.get("/mine", response_model=ApplicationOut)
def mine(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return _out(db, svc.get_mine(db, user.id))


@router.patch("/{application_id}", response_model=ApplicationOut)
def update(application_id: UUID, body: ApplicationPatch, request: Request, user: CurrentUser = Depends(require_user),
           db: Session = Depends(get_db)):
    return _out(db, svc.update(db, user=user, application_id=application_id,
                               fields=body.model_dump(exclude_unset=True), ip=client_ip(request)))


@router.post("/{application_id}/documents", status_code=201, response_model=DocumentOut)
def upload(application_id: UUID, request: Request, doc_type: DocKind = Form(...), file: UploadFile = File(...),
           user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    doc = svc.add_document(db, user=user, application_id=application_id, kind=doc_type, fileobj=file.file,
                           filename=file.filename, ip=client_ip(request))
    return {k: doc[k] for k in DocumentOut.model_fields}


@router.post("/{application_id}/documents/{doc_id}/remove")
def remove(application_id: UUID, doc_id: UUID, request: Request, user: CurrentUser = Depends(require_user),
           db: Session = Depends(get_db)):
    svc.remove_document(db, user=user, application_id=application_id, doc_id=doc_id, ip=client_ip(request))
    return {"message": "The document was removed."}


@router.get("/{application_id}/eligibility", response_model=EligibilityOut)
def eligibility(application_id: UUID, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return svc.eligibility_of(db, user=user, application_id=application_id)


@router.post("/{application_id}/submit", response_model=ApplicationOut)
def submit(application_id: UUID, request: Request, user: CurrentUser = Depends(require_user),
           db: Session = Depends(get_db)):
    return _out(db, svc.submit(db, user=user, application_id=application_id, ip=client_ip(request)))


@router.post("/{application_id}/withdraw", response_model=ApplicationOut)
def withdraw(application_id: UUID, request: Request, user: CurrentUser = Depends(require_user),
             db: Session = Depends(get_db)):
    return _out(db, svc.withdraw(db, user=user, application_id=application_id, ip=client_ip(request)))
