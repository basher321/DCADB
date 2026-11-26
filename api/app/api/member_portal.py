"""Member portal routes /v1/me/... (specs/backend/05_members.md contract 3). require_user and a members
row (else 404 not_a_member); every query uses the caller's own member id."""
from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_user
from ..db import get_db
from ..schemas.members import (ChangeRequestOut, DigitalId, MemberProfile, MembershipOut, Overview, ProfileIn,
                               RenewalOut, UpgradeIn)
from ..services import member_service as members, renewal_service, upgrade_service

router = APIRouter(prefix="/v1/me", tags=["member portal"])


def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/member", response_model=Overview)
def overview(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return members.overview(db, user.id)


@router.patch("/member", response_model=MemberProfile)
def update_profile(body: ProfileIn, request: Request, user: CurrentUser = Depends(require_user),
                   db: Session = Depends(get_db)):
    m = members.update_profile(db, user=user, fields=body.model_dump(exclude_unset=True), ip=client_ip(request))
    return members.profile_out(m, _base(request))


@router.post("/member/photo", response_model=MemberProfile)
def change_photo(request: Request, file: UploadFile = File(...), user: CurrentUser = Depends(require_user),
                 db: Session = Depends(get_db)):
    m = members.change_photo(db, user=user, fileobj=file.file, ip=client_ip(request))
    return members.profile_out(m, _base(request))


@router.get("/membership", response_model=MembershipOut)
def membership(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    m = members.own_member(db, user.id)
    return {"category": m["category_name"], "status": m["status"], "valid_until": m["valid_until"],
            "periods": renewal_service.periods(db, m["id"]), "renewal": renewal_service.renewal_state(db, m),
            "upgrade": upgrade_service.upgrade_state(db, m)}


@router.post("/membership/renew", response_model=RenewalOut, status_code=201)
def renew(request: Request, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    period, invoice, created = renewal_service.start_renewal(db, user=user, ip=client_ip(request))
    body = RenewalOut(period=period, invoice=invoice).model_dump(mode="json")
    return JSONResponse(body, status_code=201 if created else 200)


@router.post("/membership/upgrade", response_model=ChangeRequestOut, status_code=201)
def upgrade(body: UpgradeIn, request: Request, user: CurrentUser = Depends(require_user),
            db: Session = Depends(get_db)):
    return upgrade_service.request_upgrade(db, user=user, to_code=body.to_category_code, note=body.note,
                                           ip=client_ip(request))


@router.post("/membership/upgrade/cancel")
def cancel_upgrade(request: Request, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    upgrade_service.cancel_upgrade(db, user=user, ip=client_ip(request))
    return {"message": "Your upgrade request is cancelled."}


@router.get("/digital-id", response_model=DigitalId)
def digital_id(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return members.digital_id(db, user.id)


@router.get("/digital-id/qr.png")
def digital_id_png(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return Response(members.digital_id_png(db, user.id), media_type="image/png",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
