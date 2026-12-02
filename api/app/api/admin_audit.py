"""Routes /v1/admin/audit-logs (specs/backend/03_staff_audit.md). Read-only: there is no route that
changes or deletes the audit log (the database refuses it as well)."""
from datetime import date, datetime, time, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import require_permission
from ..core.errors import AppError
from ..core.pagination import decode_cursor, encode_cursor, like_prefix
from ..core.timeutil import DHAKA
from ..db import get_db
from ..schemas.audit import AUDIT_SELECT, AuditItem, AuditPage, audit_item

router = APIRouter(prefix="/v1/admin/audit-logs", tags=["admin audit"],
                   dependencies=[Depends(require_permission("audit"))])


def _query(db: Session, *, limit: int, action=None, entity_type=None, entity_id=None, actor_user_id=None,
           start=None, end=None, cursor=None):
    """Fixed SQL with optional filters; every value is a bound parameter."""
    conds, p = [], {"limit": limit}
    if action:
        if action.endswith("*"):
            conds.append("a.action LIKE :action ESCAPE '\\'")
            p["action"] = like_prefix(action[:-1])
        else:
            conds.append("a.action = :action")
            p["action"] = action
    if entity_type:
        conds.append("a.entity_type = :etype")
        p["etype"] = entity_type
    if entity_id:
        conds.append("a.entity_id = :eid")
        p["eid"] = str(entity_id)
    if actor_user_id:
        conds.append("a.actor_user_id = :actor")
        p["actor"] = str(actor_user_id)
    if start:
        conds.append("a.occurred_at >= :start")
        p["start"] = start
    if end:
        conds.append("a.occurred_at < :end")
        p["end"] = end
    if cursor:
        conds.append("(a.occurred_at < :ct OR (a.occurred_at = :ct AND a.id < :cid))")
        p["ct"], p["cid"] = cursor[0], str(cursor[1])
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    return db.execute(text(f"{AUDIT_SELECT} {where} ORDER BY a.occurred_at DESC, a.id DESC LIMIT :limit"),
                      p).mappings().all()


def _dhaka_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=DHAKA)


@router.get("", response_model=AuditPage)
def audit_logs(action: str | None = Query(None, max_length=80, pattern=r"^[a-z_]+(\.[a-z_]*)?\*?$"),
               entity_type: str | None = Query(None, max_length=60, pattern=r"^[a-z_]+$"),
               entity_id: UUID | None = None, actor_user_id: UUID | None = None,
               from_: date | None = Query(None, alias="from"), to: date | None = None,
               cursor: str | None = Query(None, max_length=200), limit: int = Query(50, ge=1, le=200),
               db: Session = Depends(get_db)):
    if from_ and to and from_ > to:
        raise AppError("bad_date_range", "The start date is after the end date.", 400)
    rows = _query(db, limit=limit + 1, action=action, entity_type=entity_type, entity_id=entity_id,
                  actor_user_id=actor_user_id, start=_dhaka_start(from_) if from_ else None,
                  end=_dhaka_start(to + timedelta(days=1)) if to else None,
                  cursor=decode_cursor(cursor) if cursor else None)
    items = [audit_item(r) for r in rows[:limit]]
    next_cursor = encode_cursor(rows[limit - 1]["occurred_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return {"items": items, "next_cursor": next_cursor}


@router.get("/recent", response_model=list[AuditItem])
def recent(db: Session = Depends(get_db)):
    return [audit_item(r) for r in _query(db, limit=10)]
