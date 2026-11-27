"""Bodies for the admin dashboard and reports (specs/backend/10_reports_assistant.md contracts 1 and 2).
Money is integer poisha (*_poisha) with a *_display text."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .audit import AuditItem


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Money(_Out):
    received_poisha: int
    received_display: str
    reversed_poisha: int
    reversed_display: str
    net_poisha: int
    net_display: str


# --- dashboard -----------------------------------------------------------------------------------------------------

class CategoryCount(_Out):
    code: str
    name: str
    count: int


class PendingApplications(_Out):
    submitted: int
    payment_pending: int
    under_review: int
    total: int


class MembersSection(_Out):
    active_members: int
    by_category: list[CategoryCount]
    pending_applications: PendingApplications
    expiring_in_30_days: int


class MonthNet(_Out):
    month: str
    net_poisha: int
    net_display: str


class MoneySection(_Out):
    month: str
    revenue_this_month: Money
    last_months: list[MonthNet]
    payments_pending_verification: int
    open_invoices: int


class NextEvent(_Out):
    id: UUID
    slug: str
    title: str
    starts_at: datetime
    city: str | None
    mode: str
    capacity: int | None
    seats_left: int | None


class EventsSection(_Out):
    month: str
    signups_this_month: int
    next_events: list[NextEvent]


class ActivitySection(_Out):
    items: list[AuditItem]


class InboxItem(_Out):
    id: UUID
    name: str
    subject: str
    created_at: datetime


class InboxSection(_Out):
    new_messages: int
    latest: list[InboxItem]


class Dashboard(_Out):
    """Only the sections the role may see are set; the route drops the rest (exclude_unset)."""
    members: MembersSection | None = None
    money: MoneySection | None = None
    events: EventsSection | None = None
    activity: ActivitySection | None = None
    inbox: InboxSection | None = None


# --- reports -------------------------------------------------------------------------------------------------------

class Category(_Out):
    code: str
    name: str


class GrowthMonth(_Out):
    month: str
    new_members: dict[str, int]
    new_total: int
    renewals: int
    upgrades: int
    expiries: int
    active_at_month_end: int
    active_at_month_end_is_estimate: bool


class GrowthReport(_Out):
    from_: date = Field(alias="from")
    to: date
    categories: list[Category]
    months: list[GrowthMonth]
    estimate_note: str

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ApplicationsReport(_Out):
    from_: date = Field(alias="from")
    to: date
    by_status: dict[str, int]
    total: int
    approved: int
    rejected: int
    avg_days_to_approval: float | None
    median_days_to_approval: float | None

    model_config = GrowthReport.model_config


class RevenuePeriod(Money):
    period: str


class RevenuePurpose(Money):
    purpose: str


class RevenueMethod(Money):
    method: str


class RevenueReport(_Out):
    from_: date = Field(alias="from")
    to: date
    group: Literal["month", "day"]
    totals: Money
    periods: list[RevenuePeriod]
    by_purpose: list[RevenuePurpose]
    by_method: list[RevenueMethod]

    model_config = GrowthReport.model_config


class DivisionRow(_Out):
    division: str
    label: str
    by_category: dict[str, int]
    total: int


class DivisionReport(_Out):
    categories: list[Category]
    divisions: list[DivisionRow]
    totals: dict[str, int]
    total: int


class EngagementReport(_Out):
    from_: date = Field(alias="from")
    to: date
    events_held: int
    registrations_confirmed: int
    attended: int
    attendance_rate: float | None
    training_enrolments: int
    training_completions: int
    cpd_points_awarded: int
    certificates_by_kind: dict[str, int]
    contact_messages_by_status: dict[str, int]
    notifications_sent: int
    notifications_read: int
    notification_read_rate: float | None

    model_config = GrowthReport.model_config
