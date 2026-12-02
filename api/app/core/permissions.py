"""Staff permission areas (specs/backend/18_staff_permissions.md, DB-24).

Effective permissions = the role's defaults + areas added for the person - areas removed. The defaults equal
the role rules that applied before BE-18, so nobody gains or loses anything until a super admin changes a list.
Super admin always has every area; a member has none.
"""
from collections.abc import Iterable

# key -> (label, roles that have it by default). Order is the order shown on the Users and staff page.
AREAS: dict[str, tuple[str, tuple[str, ...]]] = {
    "applications": ("Membership applications (review, approve, reject, applicant files)", ("admin",)),
    "members_view": ("See members and change requests", ("admin", "finance")),
    "members_edit": ("Change members, decide change requests, revoke certificates", ("admin",)),
    "categories": ("Membership types", ("admin",)),
    "finance": ("Payments, invoices, cash, finance summary, other people's receipts", ("admin", "finance")),
    "finance_reverse": ("Reverse (refund) payments", ("admin",)),
    "content": ("Website content: pages, news, notices, publications, gallery, partners, banners, media",
                ("admin", "content_editor")),
    "events": ("Events, registrations, check-in, event certificates, training", ("admin", "content_editor")),
    "committees": ("Committees and leadership", ("admin", "content_editor")),
    "messages": ("Contact messages (read, reply)", ("admin", "content_editor")),
    "broadcasts": ("Broadcast emails and the mail queue", ("admin",)),
    "assistant": ("AI assistant answers", ("admin", "content_editor")),
    "reports": ("Reports: growth, applications, members by division (also revenue and engagement)", ("admin",)),
    "audit": ("Audit log and dashboard activity", ("admin",)),
    "site_settings": ("Site settings (content settings, not the super admin Settings page)", ("admin",)),
    "users": ("Users and staff page (invite, roles, suspend, unlock)", ("admin",)),
}
KEYS: tuple[str, ...] = tuple(AREAS)
STAFF_ROLES = ("content_editor", "finance", "admin")  # roles with an editable list


def defaults(role: str) -> set[str]:
    if role == "super_admin":
        return set(KEYS)
    return {k for k, (_, roles) in AREAS.items() if role in roles}


def effective(role: str, grants: Iterable[str] | None, denies: Iterable[str] | None) -> list[str]:
    """Sorted effective keys. Unknown keys (never stored: the table CHECK refuses them) are ignored."""
    if role == "super_admin":
        return sorted(KEYS)
    if role not in STAFF_ROLES:
        return []
    have = (defaults(role) | set(grants or ())) - set(denies or ())
    return sorted(k for k in have if k in AREAS)


def split(role: str, wanted: Iterable[str]) -> tuple[list[str], list[str]]:
    """The (grants, denies) that turn the role's defaults into exactly `wanted`."""
    base, want = defaults(role), set(wanted)
    return sorted(want - base), sorted(base - want)
