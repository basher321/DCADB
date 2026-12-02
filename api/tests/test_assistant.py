"""BE-10 assistant chat and its admin (specs/backend/10_reports_assistant.md contracts 3 and 4; DB-13
starting answers), on staging, rolled back."""
import logging
import unicodedata

from sqlalchemy import text

from app.services.assistant_service import FALLBACK  # BE-16: lists the agent's topics


def ask(client, q):
    return client.post("/v1/assistant/ask", json={"question": q})


def unanswered(db):
    return db.execute(text("SELECT count(*) FROM dcab.assistant_unanswered")).scalar_one()


def test_fees_answer_is_live(client, db):
    r = ask(client, "how much is the fee")
    assert r.status_code == 200
    body = r.json()
    assert body["topic"] == "Membership fees" and len(body["suggestions"]) <= 4
    assert "Membership fees" not in body["suggestions"]
    cats = db.execute(text("""SELECT name, fee_poisha FROM dcab.membership_categories WHERE is_active
                              ORDER BY fee_poisha""")).all()
    for name, _ in cats:
        assert name in body["answer"]
    assert body["answer"].startswith(f"{cats[0][0]} is ৳")
    db.execute(text("UPDATE dcab.membership_categories SET fee_poisha = 123400 WHERE code = 'student'"))
    assert "৳1,234 per year" in ask(client, "what are the fees").json()["answer"]


def test_four_fees_exactly(client, db):
    db.execute(text("""UPDATE dcab.membership_categories SET is_active = true, fee_poisha = CASE code
                       WHEN 'student' THEN 50000 WHEN 'general' THEN 100000 WHEN 'professional' THEN 200000
                       WHEN 'life' THEN 2500000 ELSE fee_poisha END
                       WHERE code IN ('student', 'general', 'professional', 'life')"""))
    db.execute(text("""UPDATE dcab.membership_categories SET is_active = false
                       WHERE code NOT IN ('student', 'general', 'professional', 'life')"""))
    names = dict(db.execute(text("SELECT code, name FROM dcab.membership_categories")).all())
    expected = (f"{names['student']} is ৳500 per year, {names['general']} ৳1,000 per year, "
                f"{names['professional']} ৳2,000 per year and {names['life']} ৳25,000 (one time).")
    assert ask(client, "fees").json()["answer"] == expected


def test_inactive_category_leaves_the_fee_answer(client, db):
    name = db.execute(text("SELECT name FROM dcab.membership_categories WHERE code = 'professional'")).scalar_one()
    assert name in ask(client, "fees").json()["answer"]
    db.execute(text("UPDATE dcab.membership_categories SET is_active = false WHERE code = 'professional'"))
    assert name not in ask(client, "fees").json()["answer"]


def test_renewal_matches_renew(client):
    body = ask(client, "renewal").json()
    assert body["topic"] == "Renewal" and "renew" in body["answer"].lower()


def test_bangla_question_matches_fees(client):
    body = ask(client, "ফি কত").json()
    assert body["topic"] == "Membership fees" and "৳" in body["answer"]


def test_events_answer_lists_next_events(client, db, make_event):
    e = make_event(audience="public", starts_in_hours=2)  # sooner than any sample event
    body = ask(client, "upcoming events").json()
    assert body["topic"] == "Events" and body["answer"].startswith(e["title"] + " on ")


def test_hello_falls_back_and_stores_only_the_question(client, db, caplog):
    before = unanswered(db)
    with caplog.at_level(logging.INFO):
        r = ask(client, "hello")
    assert r.status_code == 200
    assert r.json()["answer"] == FALLBACK and r.json()["topic"] is None
    assert r.json()["blocks"][0] == {"type": "text", "text": FALLBACK, "title": None, "items": None, "actions": None,
                                         "code": None, "token": None}
    assert r.json()["suggestions"] == [] and len(r.json()["blocks"]) == 1
    assert unanswered(db) == before + 1
    row = db.execute(text("""SELECT * FROM dcab.assistant_unanswered ORDER BY created_at DESC, id DESC LIMIT 1""")).mappings().one()
    assert row["question"] == "hello" and row["reviewed_at"] is None and row["reviewed_by"] is None
    cols = set(db.execute(text("""SELECT column_name FROM information_schema.columns
                                  WHERE table_schema = 'dcab' AND table_name = 'assistant_unanswered'""")).scalars())
    assert cols == {"id", "question", "reviewed_at", "reviewed_by", "created_at", "updated_at"}  # nothing about the asker
    assert [getattr(rec, "assistant", None) for rec in caplog.records if rec.name == "dcab.assistant"] == ["fallback"]
    assert all("hello" not in str(vars(rec)) for rec in caplog.records)


def test_question_length(client):
    assert ask(client, "x" * 501).status_code == 422
    assert ask(client, "").status_code == 422
    assert ask(client, "x" * 500).status_code == 200


def test_twenty_first_question_in_a_minute_429(client):
    for _ in range(20):
        assert ask(client, "fees").status_code == 200
    r = ask(client, "fees")
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_requests"


def test_admin_test_endpoint_stores_nothing(client, db, signed_in):
    _, _, h = signed_in("content_editor")
    before = unanswered(db)
    audits = db.execute(text("SELECT count(*) FROM dcab.audit_logs")).scalar_one()
    r = client.post("/v1/admin/assistant/test", json={"question": "renew my membership"}, headers=h)
    assert r.status_code == 200 and r.json()["topic"] == "Renewal" and r.json()["score"] >= 1
    r = client.post("/v1/admin/assistant/test", json={"question": "hello"}, headers=h)
    assert r.json()["topic"] is None and r.json()["score"] == 0
    assert unanswered(db) == before and db.execute(text("SELECT count(*) FROM dcab.audit_logs")).scalar_one() == audits


def test_editing_answers_writes_audit(client, db, signed_in):
    uid, _, h = signed_in("content_editor")
    answers = client.get("/v1/admin/assistant/answers", headers=h).json()
    renewal = next(a for a in answers if a["topic"] == "Renewal")
    r = client.patch(f"/v1/admin/assistant/answers/{renewal['id']}", headers=h,
                     json={"answer": "Renew from your member portal.", "keywords": ["Renew", "renewal", "নবায়ন"]})
    assert r.status_code == 200 and r.json()["keywords"] == ["renew", "renewal", unicodedata.normalize("NFC", "নবায়ন")]
    assert ask(client, "renewal").json()["answer"] == "Renew from your member portal."
    r = client.post("/v1/admin/assistant/answers", headers=h,
                    json={"topic": "Training", "keywords": ["training", "course", "cpd"],
                          "answer": "See the Training page.", "order": 60})
    assert r.status_code == 201
    assert ask(client, "training courses").json()["topic"] == "Training"
    dup = client.post("/v1/admin/assistant/answers", headers=h,
                      json={"topic": "training", "keywords": ["x1"], "answer": "x"})
    assert dup.status_code == 409
    bad = client.post("/v1/admin/assistant/answers", headers=h, json={"topic": "Bad", "keywords": ["two words"],
                                                                      "answer": "x"})
    assert bad.status_code == 422
    assert client.post("/v1/admin/assistant/answers", headers=h,
                       json={"topic": "No text", "keywords": ["abc"]}).status_code == 422
    n = db.execute(text("""SELECT count(*) FROM dcab.audit_logs WHERE action = 'assistant.answer_changed'
                           AND actor_user_id = :u"""), {"u": uid}).scalar_one()
    assert n == 2
    _, _, finance = signed_in("finance")
    assert client.get("/v1/admin/assistant/answers", headers=finance).status_code == 403


def test_unanswered_review(client, db, signed_in):
    ask(client, "zzqx unknown words")
    uid, _, h = signed_in("admin")
    page = client.get("/v1/admin/assistant/unanswered?reviewed=false", headers=h).json()
    item = next(i for i in page["items"] if i["question"] == "zzqx unknown words")
    r = client.post(f"/v1/admin/assistant/unanswered/{item['id']}/reviewed", headers=h)
    assert r.status_code == 200 and r.json()["reviewed_at"]
    open_ids = {i["id"] for i in client.get("/v1/admin/assistant/unanswered?reviewed=false&limit=100",
                                            headers=h).json()["items"]}
    assert item["id"] not in open_ids
    assert db.execute(text("""SELECT count(*) FROM dcab.audit_logs WHERE action = 'assistant.question_reviewed'
                              AND actor_user_id = :u"""), {"u": uid}).scalar_one() == 1
