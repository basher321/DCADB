"""Certificates for members and admins (specs/backend/07_events_training.md contract 7)."""
import re
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_roles, require_user
from ..core.errors import AppError
from ..db import get_db
from ..schemas.certificates import CertificateOut, RevokeIn
from ..services import certificate_service as svc

router = APIRouter(prefix="/v1", tags=["certificates"])
CERT_RE = re.compile(r"^CERT-[0-9]{4}-[0-9]{5,}$")
STAFF_ROLES = ("admin", "content_editor", "super_admin")


@router.get("/me/certificates", response_model=list[CertificateOut])
def mine(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return [svc.out(c) for c in svc.mine(db, user.id)]


@router.post("/me/certificates/membership", response_model=CertificateOut)
def membership(request: Request, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return svc.out(svc.membership_certificate(db, user=user, ip=client_ip(request)))


@router.get("/me/certificates/{certificate_no}.pdf")
def pdf(certificate_no: str, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    if not CERT_RE.fullmatch(certificate_no):
        raise AppError("not_found", "No such certificate.", 404)
    path, data, number = svc.pdf_path(db, user=user, certificate_no=certificate_no, staff=user.role in STAFF_ROLES)
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
               "Content-Disposition": f'attachment; filename="{number}.pdf"'}
    if data is not None:
        return Response(data, media_type="application/pdf", headers=headers)
    if path is None or not path.is_file():
        raise AppError("not_found", "No such certificate.", 404)
    return FileResponse(path, media_type="application/pdf", headers=headers)


@router.post("/admin/certificates/{certificate_id}/revoke")
def revoke(certificate_id: UUID, body: RevokeIn, request: Request, user: CurrentUser = Depends(require_roles("admin")),
           db: Session = Depends(get_db)):
    svc.revoke(db, actor=user, certificate_id=certificate_id, reason=body.reason, ip=client_ip(request))
    return {"status": "revoked"}
