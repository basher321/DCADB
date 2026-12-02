"""Admin membership types and fees: /v1/admin/membership-categories (owner's request 2026-11-27).

Admins list, add and edit the membership categories shown on Types and fees and offered in Apply
online. Categories are never deleted (applications and members point at them); is_active hides one.
A new fee applies to applications and renewals from then on. payment_required = false (DB-20) makes
registering in the type free while keeping its fee amount. Every change writes an audit row.
"""
import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, require_permission
from ..core.errors import AppError
from ..core.numbers import fee_display
from ..db import get_db
from ..services.media_service import audit, write

router = APIRouter(prefix="/v1/admin", tags=["admin membership categories"])
admin = require_permission("categories")

DocKind = Literal["photo", "national_id", "passport", "student_id", "employment_proof", "academic_certificate",
                  "trade_license", "recommendation_letter", "other"]
COLUMNS = """id, code, name, description, eligibility_note, applicant_type, fee_poisha, billing_period,
             validity_months, required_document_kinds, benefits, has_voting_rights, committee_eligible, is_active,
             payment_required, sort_order, updated_at"""
EDITABLE = ("name", "description", "eligibility_note", "applicant_type", "fee_poisha", "billing_period",
            "validity_months", "required_document_kinds", "benefits", "has_voting_rights", "committee_eligible",
            "is_active", "payment_required", "sort_order")


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CategoryFields(_In):
    name: str | None = Field(None, min_length=2, max_length=80)
    description: str | None = Field(None, max_length=1000)
    eligibility_note: str | None = Field(None, max_length=300)
    applicant_type: Literal["individual", "organization"] | None = None
    fee_poisha: int | None = Field(None, ge=0, le=100_000_000_00)
    billing_period: Literal["annual", "one_time"] | None = None
    validity_months: int | None = Field(None, ge=1, le=120)
    required_document_kinds: list[DocKind] | None = Field(None, max_length=9)
    benefits: list[str] | None = Field(None, max_length=20)
    has_voting_rights: bool | None = None
    committee_eligible: bool | None = None
    is_active: bool | None = None
    payment_required: bool | None = None
    sort_order: int | None = Field(None, ge=0, le=10000)


class CategoryCreate(CategoryFields):
    code: str = Field(pattern=r"^[a-z][a-z_]{1,39}$")
    name: str = Field(min_length=2, max_length=80)
    fee_poisha: int = Field(ge=0, le=100_000_000_00)
    billing_period: Literal["annual", "one_time"]


class CategoryAdmin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    description: str | None
    eligibility_note: str | None
    applicant_type: str
    fee_poisha: int
    fee_display: str
    billing_period: str
    validity_months: int | None
    required_document_kinds: list[str]
    benefits: list[str]
    has_voting_rights: bool
    committee_eligible: bool
    is_active: bool
    payment_required: bool
    sort_order: int
    updated_at: datetime


def _out(r) -> dict:
    d = dict(r)
    d["fee_display"] = fee_display(d["fee_poisha"]) if d["payment_required"] else "Free registration"
    d["required_document_kinds"] = list(d["required_document_kinds"] or [])
    d["benefits"] = [str(b) for b in (d["benefits"] or [])]
    return d


def _get(db: Session, cid) -> dict:
    r = db.execute(text(f"SELECT {COLUMNS} FROM dcab.membership_categories WHERE id = :i"), {"i": str(cid)}).mappings().first()
    if r is None:
        raise AppError("not_found", "No such membership type.", 404)
    return _out(r)


def _clean(f: dict, billing: str) -> dict:
    """Billing and validity go together (a CHECK in the table): yearly types last validity_months (12 if not
    given), one-time types have none. Lists are stored as text[] and jsonb."""
    f = {k: (v.strip() or None) if isinstance(v, str) else v for k, v in f.items()}
    if "benefits" in f and f["benefits"] is not None:
        f["benefits"] = json.dumps([b.strip() for b in f["benefits"] if b and b.strip()])
    if billing == "one_time":
        f["validity_months"] = None
    elif f.get("validity_months") is None:
        f["validity_months"] = 12
    return f


def _sql_value(k: str) -> str:
    return "CAST(:benefits AS jsonb)" if k == "benefits" else ("CAST(:required_document_kinds AS text[])"
                                                                if k == "required_document_kinds" else f":{k}")


@router.get("/membership-categories", response_model=list[CategoryAdmin], dependencies=[Depends(admin)])
def list_categories(db: Session = Depends(get_db)):
    rows = db.execute(text(f"SELECT {COLUMNS} FROM dcab.membership_categories ORDER BY sort_order, name")).mappings()
    return [_out(r) for r in rows]


@router.post("/membership-categories", status_code=201, response_model=CategoryAdmin)
def create_category(body: CategoryCreate, user: CurrentUser = Depends(admin), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    f = _clean({k: v for k, v in data.items() if k in EDITABLE or k == "code"}, data["billing_period"])
    f = {k: v for k, v in f.items() if v is not None or k == "validity_months"}
    if db.execute(text("SELECT 1 FROM dcab.membership_categories WHERE code = :c OR lower(name) = lower(:n)"),
                  {"c": f["code"], "n": f["name"]}).first():
        raise AppError("category_exists", "A membership type with this code or name already exists.", 409)
    cid = write(db, f"""INSERT INTO dcab.membership_categories ({', '.join(f)})
                        VALUES ({', '.join(_sql_value(k) for k in f)}) RETURNING id""", f).scalar_one()
    audit(db, user, "membership.category_created", f"Membership type {f['name']} added", "membership_category", cid,
          {"fee_poisha": f["fee_poisha"], "billing_period": f["billing_period"]})
    db.commit()
    return _get(db, cid)


@router.patch("/membership-categories/{category_id}", response_model=CategoryAdmin)
def update_category(category_id: UUID, body: CategoryFields, user: CurrentUser = Depends(admin),
                    db: Session = Depends(get_db)):
    db.execute(text("SELECT 1 FROM dcab.membership_categories WHERE id = :i FOR UPDATE"), {"i": str(category_id)})
    cur = _get(db, category_id)
    data = body.model_dump(exclude_unset=True)
    billing = data.get("billing_period") or cur["billing_period"]
    f = _clean({k: v for k, v in data.items() if k in EDITABLE}, billing)
    if "billing_period" not in data and "validity_months" not in data:
        f.pop("validity_months", None)
    for k in ("name", "fee_poisha", "billing_period", "applicant_type", "has_voting_rights", "committee_eligible",
              "is_active", "payment_required", "sort_order", "required_document_kinds", "benefits"):
        if k in f and f[k] is None:
            f.pop(k)  # these cannot be empty; leaving them out keeps the current value
    compare = {**cur, "benefits": json.dumps(cur["benefits"])}
    changed = {k: v for k, v in f.items() if (list(v) if isinstance(v, list) else v) != compare.get(k)}
    if changed:
        write(db, f"""UPDATE dcab.membership_categories SET {', '.join(f'{k} = {_sql_value(k)}' for k in changed)}
                      WHERE id = :id""", {**changed, "id": str(category_id)})
        details = {"fields": sorted(changed)}
        if "payment_required" in changed:
            details["payment_required"] = changed["payment_required"]
        if "fee_poisha" in changed:
            details.update(fee_from=cur["fee_poisha"], fee_to=changed["fee_poisha"])
        audit(db, user, "membership.category_updated", f"Membership type {cur['name']} changed", "membership_category",
              category_id, details)
        db.commit()
    return _get(db, category_id)
