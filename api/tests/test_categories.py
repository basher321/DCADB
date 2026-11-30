"""BE-04 public fee list (specs/backend/04_applications.md)."""
from sqlalchemy import text

from app.core.money import format_taka


def test_categories_come_from_the_table(client, db):
    rows = db.execute(text("""SELECT code, fee_poisha FROM dcab.membership_categories WHERE is_active
                              ORDER BY sort_order, name""")).all()
    r = client.get("/v1/membership/categories")
    assert r.status_code == 200
    data = r.json()
    assert [(c["code"], c["fee_poisha"]) for c in data] == [(x.code, x.fee_poisha) for x in rows]
    by_code = {c["code"]: c for c in data}
    assert {"student", "general", "professional", "life"} <= set(by_code)
    assert by_code["professional"]["fee_display"] == format_taka(by_code["professional"]["fee_poisha"])
    assert by_code["life"]["billing"] == "one_time" and by_code["student"]["billing"] == "yearly"
    assert isinstance(by_code["life"]["benefits"], list) and by_code["life"]["has_voting_rights"] is True
    assert set(data[0]) == {"code", "name", "description", "eligibility_note", "billing", "fee_poisha",
                            "fee_display", "benefits", "has_voting_rights", "required_document_kinds"}


def test_fee_display_and_inactive_hidden(client, db):
    db.execute(text("UPDATE dcab.membership_categories SET fee_poisha = 200000 WHERE code = 'professional'"))
    db.execute(text("UPDATE dcab.membership_categories SET is_active = false WHERE code = 'student'"))
    data = {c["code"]: c for c in client.get("/v1/membership/categories").json()}
    assert data["professional"]["fee_display"] == "৳2,000"
    assert "student" not in data
