"""Member events and training routes (specs/backend/07_events_training.md contracts 3 and 4)."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..core.auth import api_base, CurrentUser, client_ip, require_user
from ..db import get_db
from ..schemas.events import MyRegistration
from ..schemas.training import CpdOut, EnrolOut, MyEnrolment
from ..services import registration_service, training_service

router = APIRouter(prefix="/v1", tags=["member events"])


def _base(request: Request) -> str:
    return api_base(request)


@router.get("/me/events", response_model=list[MyRegistration])
def my_events(request: Request, when: Literal["upcoming", "past"] = "upcoming",
              user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return registration_service.my_events(db, user=user, when=when, base=_base(request))


@router.post("/me/events/registrations/{registration_id}/cancel")
def cancel_registration(registration_id: UUID, request: Request, user: CurrentUser = Depends(require_user),
                        db: Session = Depends(get_db)):
    registration_service.cancel(db, user=user, registration_id=registration_id, ip=client_ip(request))
    return {"status": "cancelled"}


@router.post("/training/{slug}/enrol", status_code=201, response_model=EnrolOut)
def enrol(slug: str, request: Request, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return training_service.enrol(db, user=user, slug=slug, ip=client_ip(request))


@router.get("/me/training", response_model=list[MyEnrolment])
def my_training(request: Request, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return training_service.mine(db, user=user, base=_base(request))


@router.post("/me/training/enrolments/{enrolment_id}/withdraw")
def withdraw(enrolment_id: UUID, request: Request, user: CurrentUser = Depends(require_user),
             db: Session = Depends(get_db)):
    training_service.withdraw(db, user=user, enrolment_id=enrolment_id, ip=client_ip(request))
    return {"status": "withdrawn"}


@router.get("/me/cpd", response_model=CpdOut)
def my_cpd(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return training_service.cpd(db, user.id)
