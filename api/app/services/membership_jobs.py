"""Daily membership jobs (specs/backend/05_members.md contract 6). Each run writes one summary
audit row. Reminders are deduplicated by payload.dedupe_key on the queued email (host adaptation:
outbound_messages has no dedupe_key column and this step makes no database change)."""
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from .audit import write_audit
from .notify import notify

REMINDER_DAYS = (30, 7)
TEMPLATE = "membership.renewal_reminder"


def expire_members(db: Session, today: date) -> int:
    ids = db.execute(text("""UPDATE dcab.members SET status = 'expired'
                             WHERE status = 'active' AND valid_until < :today RETURNING id"""),
                     {"today": today}).scalars().all()
    write_audit(db, "member.expired_batch", f"{len(ids)} memberships expired on {today}", None, None, None,
                details={"count": len(ids), "date": str(today)}, entity_type="member", entity_id=None)
    return len(ids)


def queue_renewal_reminders(db: Session, today: date) -> int:
    count = 0
    for days in REMINDER_DAYS:
        due = today + timedelta(days=days)
        rows = db.execute(text("""SELECT m.id, m.user_id, m.member_no, m.valid_until
                                  FROM dcab.members m JOIN dcab.membership_categories c ON c.id = m.category_id
                                  WHERE m.status = 'active' AND c.billing_period = 'annual' AND m.valid_until = :d
                                  ORDER BY m.id"""), {"d": due}).mappings().all()
        for m in rows:
            key = f"renewal_reminder:{m['id']}:{m['valid_until']}:{days}"
            seen = db.execute(text("""SELECT 1 FROM dcab.outbound_messages WHERE user_id = :u AND template = :t
                                      AND payload->>'dedupe_key' = :k LIMIT 1"""),
                              {"u": m["user_id"], "t": TEMPLATE, "k": key}).first()
            if seen:
                continue
            notify(db, user_id=m["user_id"], kind="membership", template=TEMPLATE,
                   title=f"Your DCAB membership ends in {days} days",
                   body=f"Membership {m['member_no']} is valid until {m['valid_until']:%d %B %Y}. You can renew "
                        "from your member portal.", extra_payload={"dedupe_key": key})
            count += 1
    write_audit(db, "member.renewal_reminders_batch", f"{count} renewal reminders queued on {today}", None, None,
                None, details={"count": count, "date": str(today)}, entity_type="member", entity_id=None)
    return count
