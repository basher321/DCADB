"""BE-03 audit log routes (specs/backend/03_staff_audit.md), rolled back."""
from sqlalchemy import text

REASON = {"reason": "Audit test reason"}


def test_each_change_writes_one_row_with_actor_and_details(client, db, signed_in):
    aid, _, h = signed_in("admin")
    mid, _, _ = signed_in("member")
    client.patch(f"/v1/admin/users/{mid}/role", json={"role": "content_editor"}, headers=h)
    client.post(f"/v1/admin/users/{mid}/suspend", json=REASON, headers=h)
    client.post(f"/v1/admin/users/{mid}/restore", json=REASON, headers=h)
    client.post(f"/v1/admin/users/{mid}/unlock", headers=h)
    client.post(f"/v1/admin/users/{mid}/archive", json=REASON, headers=h)

    r = client.get("/v1/admin/audit-logs", params={"entity_type": "user", "entity_id": mid}, headers=h)
    assert r.status_code == 200
    items = r.json()["items"]
    # one transaction: every row has the same occurred_at, so compare as a set
    assert sorted(i["action"] for i in items) == sorted(["user.archived", "user.unlocked", "user.restored",
                                                         "user.suspended", "user.role_changed"])
    for i in items:
        assert i["actor"]["id"] == aid and i["actor"]["role"] == "admin" and i["entity_id"] == mid
        assert i["ip"] == "203.0.113.9"
    by_action = {i["action"]: i for i in items}
    assert by_action["user.role_changed"]["details"] == {"from": "member", "to": "content_editor"}
    assert by_action["user.archived"]["details"] == {"reason": REASON["reason"], "from_status": "active"}

    prefix = client.get("/v1/admin/audit-logs", params={"action": "user.*", "entity_id": mid}, headers=h).json()
    assert len(prefix["items"]) == 5 and all(i["action"].startswith("user.") for i in prefix["items"])
    exact = client.get("/v1/admin/audit-logs", params={"action": "user.unlocked", "entity_id": mid}, headers=h)
    assert [i["action"] for i in exact.json()["items"]] == ["user.unlocked"]
    by_actor = client.get("/v1/admin/audit-logs", params={"actor_user_id": aid}, headers=h).json()
    assert len(by_actor["items"]) == 5


def test_cursor_pages_have_no_gaps_or_repeats(client, db, signed_in):
    """All rows here share one occurred_at (one transaction), so the id tie-break is exercised."""
    _, _, h = signed_in("admin")
    mid, _, _ = signed_in("member")
    for i in range(7):
        db.execute(text("""INSERT INTO dcab.audit_logs (action, entity_type, entity_id, summary)
                           VALUES ('test.paging', 'user', :u, :s)"""), {"u": mid, "s": f"row {i}"})
    all_ids = db.execute(text("SELECT id::text FROM dcab.audit_logs WHERE entity_id = :u "
                              "ORDER BY occurred_at DESC, id DESC"), {"u": mid}).scalars().all()
    seen, cursor, pages = [], None, 0
    while True:
        params = {"entity_id": mid, "limit": 3, **({"cursor": cursor} if cursor else {})}
        page = client.get("/v1/admin/audit-logs", params=params, headers=h).json()
        seen += [i["id"] for i in page["items"]]
        pages += 1
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert pages == 3 and seen == all_ids and len(set(seen)) == 7


def test_bad_cursor_dates_and_recent(client, db, signed_in):
    _, _, h = signed_in("admin")
    for bad in ("not-a-cursor", "eyJ0IjoxfQ", "e30"):
        r = client.get("/v1/admin/audit-logs", params={"cursor": bad}, headers=h)
        assert r.status_code == 400 and r.json()["error"]["code"] == "bad_cursor", bad
    r = client.get("/v1/admin/audit-logs", params={"from": "2026-05-02", "to": "2026-05-01"}, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_date_range"
    assert client.get("/v1/admin/audit-logs", params={"limit": 201}, headers=h).status_code == 422

    mid, _, _ = signed_in("member")
    for i in range(12):
        db.execute(text("INSERT INTO dcab.audit_logs (action, entity_type, entity_id, summary) "
                        "VALUES ('test.recent', 'user', :u, 'x')"), {"u": mid})
    recent = client.get("/v1/admin/audit-logs/recent", headers=h)
    assert recent.status_code == 200 and len(recent.json()) == 10

    today = db.execute(text("SELECT (now() AT TIME ZONE 'Asia/Dhaka')::date")).scalar_one()
    r = client.get("/v1/admin/audit-logs", params={"from": str(today), "to": str(today), "entity_id": mid,
                                                   "limit": 200}, headers=h)
    assert len(r.json()["items"]) == 12
