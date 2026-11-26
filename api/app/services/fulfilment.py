"""What a paid invoice unlocks (specs/backend/06_finance.md contract 5): invoice purpose -> hand-off.
Runs inside post(), in the same transaction; a FulfilmentError rolls the whole posting back.
Later steps (BE-07 events and training) add their own purposes with register()."""
from typing import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session


class FulfilmentError(Exception):
    pass


_registry: dict[str, Callable] = {}


def register(purpose: str, handler: Callable) -> None:
    _registry[purpose] = handler


def run(db: Session, invoice) -> None:
    handler = _registry.get(invoice["purpose"])
    if handler is not None:
        handler(db, invoice)


def _application_fee(db: Session, invoice) -> None:
    from .approval_service import mark_application_paid
    status = db.execute(text("SELECT status FROM dcab.membership_applications WHERE id = :a FOR UPDATE"),
                        {"a": invoice["application_id"]}).scalar_one()
    if status in ("withdrawn", "rejected"):
        raise FulfilmentError(f"the application is {status}")
    mark_application_paid(db, invoice["application_id"])  # payment_pending -> under_review; otherwise the
    # paid invoice is picked up when the applicant submits again (BE-04 submit)


def _renewal_fee(db: Session, invoice) -> None:
    from .renewal_service import mark_renewal_paid
    status = db.execute(text("SELECT status FROM dcab.membership_periods WHERE id = :p FOR UPDATE"),
                        {"p": invoice["membership_period_id"]}).scalar_one()
    if status == "cancelled":
        raise FulfilmentError("the renewal period is cancelled")
    mark_renewal_paid(db, invoice["membership_period_id"])


def _upgrade_fee(db: Session, invoice) -> None:
    from .upgrade_service import mark_upgrade_paid
    status = db.execute(text("SELECT status FROM dcab.membership_change_requests WHERE id = :r FOR UPDATE"),
                        {"r": invoice["change_request_id"]}).scalar_one()
    if status in ("cancelled", "rejected"):
        raise FulfilmentError(f"the upgrade request is {status}")
    mark_upgrade_paid(db, invoice["change_request_id"])


register("application_fee", _application_fee)
register("renewal_fee", _renewal_fee)
register("upgrade_fee", _upgrade_fee)
