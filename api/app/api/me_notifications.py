"""Member notifications and preferences (specs/backend/09_notifications_messages.md contract 3)."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_user
from ..db import get_db
from ..schemas.notifications import NotificationPage, Preferences, UnreadCount
from ..services import notification_service as svc

router = APIRouter(prefix="/v1/me", tags=["notifications"])


@router.get("/notifications", response_model=NotificationPage)
def notifications(unread_only: bool = False, cursor: str | None = Query(None, max_length=200),
                  limit: int = Query(20, ge=1, le=50), user: CurrentUser = Depends(require_user),
                  db: Session = Depends(get_db)):
    items, nxt = svc.list_mine(db, user_id=user.id, unread_only=unread_only, cursor=cursor, limit=limit)
    return {"items": items, "next_cursor": nxt}


@router.get("/notifications/unread-count", response_model=UnreadCount)
def unread_count(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return {"unread": svc.unread_count(db, user.id)}


@router.post("/notifications/read-all")
def read_all(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return {"marked": svc.mark_all_read(db, user_id=user.id)}


@router.post("/notifications/{notification_id}/read")
def read(notification_id: UUID, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    svc.mark_read(db, user_id=user.id, notification_id=notification_id)
    return {"status": "read"}


@router.get("/notification-preferences", response_model=Preferences)
def get_preferences(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    return svc.preferences(db, user.id)


@router.put("/notification-preferences", response_model=Preferences)
def put_preferences(body: Preferences, request: Request, user: CurrentUser = Depends(require_user),
                    db: Session = Depends(get_db)):
    return svc.set_preferences(db, user=user, email_enabled=body.email_optional_enabled,
                               sms_enabled=body.sms_optional_enabled, ip=client_ip(request))
