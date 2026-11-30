"""GET /v1/membership/categories (specs/backend/04_applications.md; host adaptation of /api/v1).
Fees come only from membership_categories."""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.numbers import fee_display
from ..db import get_db
from ..schemas.applications import CategoryOut

router = APIRouter(prefix="/v1/membership", tags=["membership"])


@router.get("/categories", response_model=list[CategoryOut])
def categories(db: Session = Depends(get_db)):
    rows = db.execute(text("""SELECT code, name, description, eligibility_note, billing_period,
                                     CASE WHEN payment_required THEN fee_poisha ELSE 0 END AS fee_poisha, benefits,
                                     has_voting_rights, required_document_kinds
                              FROM dcab.membership_categories WHERE is_active ORDER BY sort_order, name""")).mappings()
    return [{"code": r["code"], "name": r["name"], "description": r["description"],
             "eligibility_note": r["eligibility_note"],
             "billing": "yearly" if r["billing_period"] == "annual" else "one_time",
             "fee_poisha": r["fee_poisha"], "fee_display": fee_display(r["fee_poisha"]) if r["fee_poisha"] else "Free registration",
             "benefits": r["benefits"] or [], "has_voting_rights": r["has_voting_rights"],
             "required_document_kinds": list(r["required_document_kinds"] or [])} for r in rows]
