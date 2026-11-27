"""Public contact form (specs/backend/09_notifications_messages.md contract 5)."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..core.auth import client_ip
from ..db import get_db
from ..schemas.contact import ContactIn
from ..services import contact_service

router = APIRouter(prefix="/v1", tags=["contact"])


@router.post("/contact", status_code=201)
def contact(body: ContactIn, request: Request, db: Session = Depends(get_db)):
    contact_service.submit(db, name=body.name, email=body.email, phone=body.phone, subject=body.subject,
                           message=body.message, trap=body.website, ip=client_ip(request),
                           user_agent=request.headers.get("user-agent"))
    return {"message": "Thank you. We will get back to you soon."}
