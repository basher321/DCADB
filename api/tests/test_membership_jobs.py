"""BE-05 daily jobs (rolled back). The jobs run on a far-future date so only test members match."""
from datetime import date, timedelta

from sqlalchemy import text

from app.services import membership_jobs

DAY = date(2097, 6, 1)  # no sample member has dates near this


def test_expire_members(db, make_member):
    gone = make_member(valid_until=DAY - timedelta(days=1), joined_on=date(2097, 1, 1))
    today = make_member(valid_until=DAY, joined_on=date(2097, 1, 1))
    future = make_member(valid_until=DAY + timedelta(days=5), joined_on=date(2097, 1, 1))
    before = db.execute(text("SELECT count(*) FROM dcab.members WHERE status = 'active' AND valid_until < :d"),
                        {"d": DAY}).scalar_one()
    n = membership_jobs.expire_members(db, DAY)
    assert n == before
    status = dict(db.execute(text("SELECT id::text, status FROM dcab.members WHERE id IN (:a, :b, :c)"),
                             {"a": gone["member_id"], "b": today["member_id"], "c": future["member_id"]}).all())
    assert status == {gone["member_id"]: "expired", today["member_id"]: "active", future["member_id"]: "active"}
    rows = db.execute(text("SELECT details FROM dcab.audit_logs WHERE action = 'member.expired_batch' "
                           "AND details->>'date' = :d"), {"d": str(DAY)}).scalars().all()
    assert len(rows) == 1 and rows[0]["count"] == n
    assert membership_jobs.expire_members(db, DAY) == 0  # second run expires nobody new


def test_renewal_reminders_once(db, make_member):
    d30 = make_member(valid_until=DAY + timedelta(days=30), joined_on=date(2097, 1, 1))
    d7 = make_member(valid_until=DAY + timedelta(days=7), joined_on=date(2097, 1, 1))
    d8 = make_member(valid_until=DAY + timedelta(days=8), joined_on=date(2097, 1, 1))
    make_member("life")
    n = membership_jobs.queue_renewal_reminders(db, DAY)
    assert n == 2
    keys = db.execute(text("""SELECT user_id::text, payload->>'dedupe_key' FROM dcab.outbound_messages
                              WHERE template = 'membership.renewal_reminder' AND user_id IN (:a, :b, :c)"""),
                      {"a": d30["user_id"], "b": d7["user_id"], "c": d8["user_id"]}).all()
    assert dict(keys) == {d30["user_id"]: f"renewal_reminder:{d30['member_id']}:{DAY + timedelta(days=30)}:30",
                          d7["user_id"]: f"renewal_reminder:{d7['member_id']}:{DAY + timedelta(days=7)}:7"}
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id IN (:a, :b)"),
                      {"a": d30["user_id"], "b": d7["user_id"]}).scalar_one() == 2
    assert membership_jobs.queue_renewal_reminders(db, DAY) == 0  # second run queues none
