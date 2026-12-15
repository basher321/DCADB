"""BE-16 assistant agent (specs/backend/16_assistant_agent.md): database-only answers with UI blocks, AI
providers with failover that may only pick the topic. On staging, rolled back; no provider is called."""
import pytest
from sqlalchemy import text

from app.services import agent_service, assistant_service, llm_service


def ask(client, q):
    r = client.post("/v1/assistant/ask", json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


def cards(body):
    return [c for b in body["blocks"] if b["type"] == "cards" for c in b["items"]]


def actions(body):
    return [a for b in body["blocks"] if b["type"] == "actions" for a in b["actions"]]


def test_fees_come_from_the_database_with_cards(client, db):
    db.execute(text("UPDATE dcab.membership_categories SET fee_poisha = 123400, payment_required = true "
                    "WHERE code = 'professional'"))
    db.execute(text("UPDATE dcab.membership_categories SET payment_required = false WHERE code = 'student'"))
    body = ask(client, "membership types")
    by = {c["title"]: c for c in cards(body)}
    names = dict(db.execute(text("SELECT code, name FROM dcab.membership_categories")).all())
    assert by[names["professional"]]["badge"] == "৳1,234 per year"
    assert by[names["student"]]["badge"] == "Free registration"
    assert by[names["student"]]["action"] == {"label": "Apply for this", "kind": "apply", "value": "student"}
    assert "৳1,234 per year" in body["answer"]


def test_leadership_and_committees_from_rows(client, db):
    from app.services.committee_service import leadership, public_committees
    leaders = leadership(db)
    body = ask(client, "who is the president")
    assert body["topic"] == "Leadership"
    assert [c["title"] for c in cards(body)] == [r["full_name"] for r in leaders][:agent_service.MAX_CARDS]
    for r in leaders[:3]:
        assert r["full_name"] in body["answer"]
    body = ask(client, "committees")
    assert [c["title"] for c in cards(body)] == [r["name"] for r in public_committees(db)][:agent_service.MAX_CARDS]


def test_events_training_publications_partners_topics(client, db):
    for q, topic in (("upcoming seminar", "Events"), ("training courses", "Training"),
                     ("journal publications", "Publications"), ("partners", "Partners")):
        body = ask(client, q)
        assert body["topic"] in (topic, "Events" if topic == "Events" else topic), (q, body["topic"])
        assert body["blocks"] and body["blocks"][0]["type"] == "text" and body["answer"]


def test_directory_counts_and_search(client, db):
    total = db.execute(text("SELECT count(*) FROM dcab.member_directory_v")).scalar_one()
    body = ask(client, "member directory")
    assert body["topic"] == "Member directory" and f"lists {total} of them" in body["answer"]
    row = db.execute(text("SELECT full_name FROM dcab.member_directory_v ORDER BY full_name LIMIT 1")).first()
    if row:
        last = row[0].split()[-1]
        body = ask(client, f"find {last}")
        assert any(last.lower() in c["title"].lower() or last.lower() in (c["subtitle"] or "").lower()
                   for c in cards(body)), body
    assert agent_service.directory_query("find someone called Rahman at Dhaka") == "rahman dhaka"
    row = db.execute(text("SELECT full_name, city FROM dcab.member_directory_v WHERE city IS NOT NULL "
                          "ORDER BY full_name LIMIT 1")).first()
    if row:  # each word matches on its own: a name word plus the city
        _, found = agent_service.directory(db, "", f"{row[0].split()[0]} {row[1]}")
        assert any(c["title"] == row[0] for b in found if b["type"] == "cards" for c in b["items"])
    body = ask(client, "find zzqxnobody")
    assert 'No member in the public directory matches "zzqxnobody"' in body["answer"]


def test_how_to_apply_lists_documents_per_type_and_offers_the_chat_flow(client, db):
    db.execute(text("UPDATE dcab.membership_categories SET required_document_kinds = ARRAY['photo','trade_license'] "
                    "WHERE code = 'general'"))
    body = ask(client, "how to join")
    assert {"label": "Start my application here", "kind": "apply", "value": ""} in actions(body)
    general = db.execute(text("SELECT name FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    card = next(c for c in cards(body) if c["title"] == general)
    assert card["body"] == "Documents: Photo, Trade licence"


def test_out_of_scope_falls_back_and_stores_the_question(client, db):
    before = db.execute(text("SELECT count(*) FROM dcab.assistant_unanswered")).scalar_one()
    body = ask(client, "zzqx weather tomorrow")
    assert body["answer"] == assistant_service.FALLBACK and body["topic"] is None
    assert actions(body) == [] and body["suggestions"] == [] and len(body["blocks"]) == 1  # one short line only
    assert db.execute(text("SELECT count(*) FROM dcab.assistant_unanswered")).scalar_one() == before + 1


@pytest.fixture()
def two_providers(monkeypatch):
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [
        {"name": "claude", "model": "claude-opus-5-5", "api_key": "k1"},
        {"name": "groq", "model": "llama-3.3-70b-versatile", "api_key": "k2"}])
    calls = []

    def fake_call(p, system, user, max_tokens=2000):
        calls.append(p["name"])
        return fake_call.replies.get(p["name"])
    fake_call.replies = {}
    monkeypatch.setattr(llm_service, "call", fake_call)
    return fake_call, calls


def test_failover_to_the_next_provider_then_database_answer(client, db, two_providers):
    fake, calls = two_providers
    fake.replies = {"claude": None, "groq": 'Sure! {"topic": "leadership", "query": ""}'}
    body = ask(client, "zzqx tell me the people running dcab")
    # BE-23: after the routing calls the providers are asked to write the answer; JSON replies are not used
    assert calls[:2] == ["claude", "groq"] and body["topic"] == "Leadership"
    assert body["answer"].startswith("DCAB leadership")


def test_provider_prose_is_never_shown(client, db, two_providers):
    fake, calls = two_providers
    fake.replies = {"claude": "The fee is 999 taka.", "groq": '{"topic": "made_up", "query": ""}'}
    body = ask(client, "zzqx something odd")
    assert body["answer"] == assistant_service.FALLBACK and "999" not in str(body)
    fake.replies = {"claude": '{"topic": "other", "query": ""}'}
    assert ask(client, "zzqx something else")["answer"] == assistant_service.FALLBACK


def test_directory_search_word_from_the_provider(client, db, two_providers):
    fake, _ = two_providers
    fake.replies = {"claude": '{"topic": "directory", "query": "zzqxnobody"}'}
    body = ask(client, "zzqx is there someone called zzqxnobody")
    assert body["topic"] == "Member directory" and "zzqxnobody" in body["answer"]


def test_parse_route():
    topics = agent_service.classifier_topics()
    assert llm_service.parse_route('{"topic": "events", "query": ""}', topics) == {"topic": "events", "query": ""}
    assert llm_service.parse_route("```json\n{\"topic\": \"Fees\"}\n```", topics) == {"topic": "fees", "query": ""}
    assert llm_service.parse_route("no json here", topics) is None
    assert llm_service.parse_route('{"topic": "weather"}', topics) is None
    assert llm_service.parse_route(None, topics) is None


def test_order_and_providers_from_settings(client, db, signed_in):
    _, _, h = signed_in("super_admin")
    for k, v in (("llm.enabled", "true"), ("llm.order", "groq,claude"), ("llm.api_key", None),
                 ("llm.openai_api_key", None), ("llm.gemini_api_key", None),
                 ("llm.groq_api_key", "gsk_" + "a" * 40)):
        assert client.put(f"/v1/admin/settings/{k}", json={"value": v}, headers=h).status_code == 200, k
    assert llm_service.order(db) == ["groq", "claude", "openai", "gemini"]
    found = llm_service.providers(db)
    assert [p["name"] for p in found] == ["groq"] and found[0]["model"] == "llama-3.3-70b-versatile"
    listed = {s["key"]: s for s in client.get("/v1/admin/settings", headers=h).json()}
    assert listed["llm.groq_api_key"]["value"] is None and listed["llm.groq_api_key"]["is_set"] is True
    assert client.put("/v1/admin/settings/llm.order", json={"value": "claude,bard"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/llm.groq_api_key", json={"value": "nope"}, headers=h).status_code == 422
    raw = db.execute(text("SELECT value_encrypted, is_secret FROM dcab.integration_settings "
                          "WHERE key = 'llm.groq_api_key'")).one()
    assert raw.is_secret and "gsk_" not in raw.value_encrypted


def test_settings_test_endpoint_reports_each_provider(client, db, signed_in, monkeypatch):
    _, _, h = signed_in("super_admin")
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [
        {"name": "claude", "model": "claude-opus-5-5", "api_key": "k1"},
        {"name": "openai", "model": "gpt-5-mini", "api_key": "k2"}])
    monkeypatch.setattr(llm_service, "ask_provider",
                        lambda p, facts, q: None if p["name"] == "claude" else "DCAB is an association.")
    r = client.post("/v1/admin/settings/llm/test", headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["model"] == "gpt-5-mini" and [(x["provider"], x["ok"]) for x in out["results"]] == [
        ("claude", False), ("openai", True)]
    monkeypatch.setattr(llm_service, "ask_provider", lambda p, facts, q: None)
    assert client.post("/v1/admin/settings/llm/test", headers=h).status_code == 502
