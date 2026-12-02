"""Admin reports with CSV export (specs/backend/10_reports_assistant.md contract 2). Read-only; each
report is cached 5 minutes per role and filter; every CSV export writes audit report.exported."""
from datetime import date
from typing import Callable, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..core import cache
from ..core.auth import CurrentUser, client_ip, require_permission
from ..core.numbers import dhaka_today
from ..db import get_db
from ..schemas.reports import ApplicationsReport, DivisionReport, EngagementReport, GrowthReport, RevenueReport
from ..services import report_service as rs
from ..services.audit import write_audit

router = APIRouter(prefix="/v1/admin/reports", tags=["admin reports"])
admin = require_permission("reports")
money_roles = require_permission("finance", "reports")
engagement_roles = require_permission("events", "reports")
TTL = 300


def _cached(name: str, role: str, filters: tuple, make: Callable[[], dict]) -> dict:
    return cache.get_or_set(("report", name, role) + filters, TTL, make)


def _csv(db: Session, request: Request, user: CurrentUser, name: str, data: dict, start=None, end=None) -> Response:
    body = rs.to_csv(name, data)
    write_audit(db, "report.exported", f"Report {name} exported" + (f" ({start} to {end})" if start else ""),
                user.id, user.role, client_ip(request),
                details={"report": name, "from": str(start) if start else None, "to": str(end) if end else None},
                entity_type=None, entity_id=None)
    db.commit()
    suffix = f"-{start}-{end}" if start else ""
    return Response(body.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="dcab-{name}{suffix}.csv"',
                             "Cache-Control": "no-store"})


# --- a. membership growth (admin) --------------------------------------------------------------------------------

def _growth(db, user, start, end):
    rs.check_range(start, end)
    today = dhaka_today()
    return _cached("membership-growth", user.role, (start, end, today),
                   lambda: rs.membership_growth(db, start, end, today))


@router.get("/membership-growth", response_model=GrowthReport)
def membership_growth(from_: date = Query(..., alias="from"), to: date = Query(...),
                      user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _growth(db, user, from_, to)


@router.get("/membership-growth.csv")
def membership_growth_csv(request: Request, from_: date = Query(..., alias="from"), to: date = Query(...),
                          user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _csv(db, request, user, "membership-growth", _growth(db, user, from_, to), from_, to)


# --- b. applications (admin) -------------------------------------------------------------------------------------

def _applications(db, user, start, end):
    rs.check_range(start, end)
    return _cached("applications", user.role, (start, end), lambda: rs.applications(db, start, end))


@router.get("/applications", response_model=ApplicationsReport)
def applications(from_: date = Query(..., alias="from"), to: date = Query(...), user: CurrentUser = Depends(admin),
                 db: Session = Depends(get_db)):
    return _applications(db, user, from_, to)


@router.get("/applications.csv")
def applications_csv(request: Request, from_: date = Query(..., alias="from"), to: date = Query(...),
                     user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _csv(db, request, user, "applications", _applications(db, user, from_, to), from_, to)


# --- c. revenue (admin, finance) ---------------------------------------------------------------------------------

def _revenue(db, user, start, end, group):
    rs.check_range(start, end)
    return _cached("revenue", user.role, (start, end, group), lambda: rs.revenue(db, start, end, group))


@router.get("/revenue", response_model=RevenueReport)
def revenue(from_: date = Query(..., alias="from"), to: date = Query(...), group: Literal["month", "day"] = "month",
            user: CurrentUser = Depends(money_roles), db: Session = Depends(get_db)):
    return _revenue(db, user, from_, to, group)


@router.get("/revenue.csv")
def revenue_csv(request: Request, from_: date = Query(..., alias="from"), to: date = Query(...),
                group: Literal["month", "day"] = "month", user: CurrentUser = Depends(money_roles),
                db: Session = Depends(get_db)):
    return _csv(db, request, user, "revenue", _revenue(db, user, from_, to, group), from_, to)


# --- d. members by division (admin) ------------------------------------------------------------------------------

def _divisions(db, user):
    return _cached("members-by-division", user.role, (), lambda: rs.members_by_division(db))


@router.get("/members-by-division", response_model=DivisionReport)
def members_by_division(user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _divisions(db, user)


@router.get("/members-by-division.csv")
def members_by_division_csv(request: Request, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    return _csv(db, request, user, "members-by-division", _divisions(db, user))


# --- e. engagement (admin, content_editor) -----------------------------------------------------------------------

def _engagement(db, user, start, end):
    rs.check_range(start, end)
    return _cached("engagement", user.role, (start, end), lambda: rs.engagement(db, start, end))


@router.get("/engagement", response_model=EngagementReport)
def engagement(from_: date = Query(..., alias="from"), to: date = Query(...),
               user: CurrentUser = Depends(engagement_roles), db: Session = Depends(get_db)):
    return _engagement(db, user, from_, to)


@router.get("/engagement.csv")
def engagement_csv(request: Request, from_: date = Query(..., alias="from"), to: date = Query(...),
                   user: CurrentUser = Depends(engagement_roles), db: Session = Depends(get_db)):
    return _csv(db, request, user, "engagement", _engagement(db, user, from_, to), from_, to)
