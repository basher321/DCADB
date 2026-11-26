"""Bodies for payments, receipts, refunds and finance reports (specs/backend/06_finance.md).
Extra fields are refused; money fields end in _poisha and are integers."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

PaymentStatus = Literal["pending", "posted", "failed", "rejected"]
PaymentMethod = Literal["sslcommerz", "bkash_manual", "nagad_manual", "rocket_manual", "bank_manual", "cash"]
ManualMethod = Literal["bkash", "nagad", "rocket", "bank_transfer"]
InvoiceStatus = Literal["open", "paid", "cancelled"]
InvoicePurpose = Literal["application_fee", "membership_fee", "renewal_fee", "upgrade_fee", "event_fee",
                         "training_fee", "donation", "other"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean(v: str) -> str:
    return " ".join(v.split())


class GatewayUrl(_Out):
    gateway_url: str


class ManualCreated(_Out):
    payment_id: UUID
    status: PaymentStatus


class ReasonIn(_In):
    reason: str

    @field_validator("reason")
    @classmethod
    def _r(cls, v: str) -> str:
        v = _clean(v)
        if not 5 <= len(v) <= 300:
            raise ValueError("give a reason of 5 to 300 characters")
        return v


class ReverseIn(_In):
    kind: Literal["refund", "chargeback", "correction"]
    reason: str

    @field_validator("reason")
    @classmethod
    def _r(cls, v: str) -> str:
        v = _clean(v)
        if not 5 <= len(v) <= 490:
            raise ValueError("give a reason of 5 to 490 characters")
        return v


class CashIn(_In):
    reference: str

    @field_validator("reference")
    @classmethod
    def _r(cls, v: str) -> str:
        v = _clean(v)
        if not 4 <= len(v) <= 100:
            raise ValueError("give a reference of 4 to 100 characters")
        return v


class PaymentRow(_Out):
    id: UUID
    invoice_id: UUID
    invoice_no: str
    method: PaymentMethod
    amount_poisha: int
    status: PaymentStatus
    awaiting_verification: bool
    reference: str | None
    payer_account: str | None
    failure_reason: str | None
    note: str | None
    refunded_poisha: int
    created_at: datetime
    posted_at: datetime | None
    receipt_no: str | None


class PaymentPage(_Out):
    items: list[PaymentRow]
    page: int
    limit: int
    total: int


class InvoiceRow(_Out):
    id: UUID
    invoice_no: str
    purpose: InvoicePurpose
    description: str
    total_poisha: int
    amount_display: str
    status: InvoiceStatus
    refunded: bool
    created_at: datetime
    paid_at: datetime | None
    receipt_no: str | None


class InvoicePage(_Out):
    items: list[InvoiceRow]
    page: int
    limit: int
    total: int


class InvoiceDetail(InvoiceRow):
    payments: list[PaymentRow]


class GatewayEvent(_Out):
    id: UUID
    kind: str
    result: str
    received_at: datetime
    note: str | None


class PaymentDetail(_Out):
    payment: PaymentRow
    invoice: InvoiceRow
    payer_email: str
    events: list[GatewayEvent]
    proof_url: str | None


class ReverseOut(_Out):
    refund_id: UUID
    reference: str | None


class MonthTotal(_Out):
    month: str
    net_poisha: int


class Summary(_Out):
    month: str
    received_poisha: int
    reversed_poisha: int
    net_poisha: int
    pending_verification: int
    open_invoices: int
    last_months: list[MonthTotal]


class DailyRow(_Out):
    day: date
    method: str
    payments_count: int
    amount_poisha: int
