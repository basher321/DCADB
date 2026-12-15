"""BE-23 (specs/backend/23_chat_whatsapp_ai.md): WhatsApp support numbers for members and staff, AI-written
answers from DCAB's facts only, and the chosen language. On staging, rolled back; no provider is called."""
from datetime import date
from urllib.parse import unquote

import pytest
from sqlalchemy import text

from app.services import agent_service, assistant_service, llm_service
from app.settings_admin import _store, whatsapp_lines

NUMBERS = "Membership: 01712-345678\nGeneral support: +8801812345678"


def ask(client, q, **extra):
    r = client.post("/v1/assistant/ask", json={"question": q, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def unanswered(db):
    return db.execute(text("SELECT count(*) FROM dcab.assistant_unanswered")).scalar_one()


# --- the setting --------------------------------------------------------------------------------------------------

def test_whatsapp_lines_are_checked_and_normalised():
    assert whatsapp_lines(NUMBERS) == [{"label": "Membership", "number": "8801712345678"},
                                       {"label": "General support", "number": "8801812345678"}]
    assert whatsapp_lines("Help: 8801912345678\n\n") == [{"label": "Help", "number": "8801912345678"}]
    for bad in ("", "01712345678", "Help: 0171234567", "Help: 02712345678", "Help: abc",
                "\n".join(f"L{i}: 0171234567{i}" for i in range(7))):
        with pytest.raises(ValueError):
            whatsapp_lines(bad)


def test_super_admin_saves_whatsapp_numbers(client, signed_in):
    _, _, h = signed_in("super_admin")
    _, _, admin = signed_in("admin")
    assert client.put("/v1/admin/settings/whatsapp.numbers", json={"value": NUMBERS}, headers=admin).status_code == 403
    assert client.put("/v1/admin/settings/whatsapp.numbers", json={"value": "Help: 123"}, headers=h).status_code == 422
    r = client.put("/v1/admin/settings/whatsapp.numbers", json={"value": NUMBERS}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["value"] == "Membership: 8801712345678\nGeneral support: 8801812345678"
    row = next(s for s in client.get("/v1/admin/settings", headers=h).json() if s["key"] == "whatsapp.numbers")
    assert row["group"] == "whatsapp" and row["secret"] is False and row["is_set"] is True


# --- GET /v1/assistant/whatsapp -----------------------------------------------------------------------------------

@pytest.fixture()
def numbers(db):
    _store(db, "whatsapp.numbers", "Membership: 8801712345678\nGeneral support: 8801812345678", False, None)


def test_only_members_and_staff_get_the_numbers(client, db, signed_in, make_member, numbers):
    empty = {"numbers": [], "text": ""}
    assert client.get("/v1/assistant/whatsapp").json() == empty  # signed out
    _, _, plain = signed_in("member")  # an account without membership
    assert client.get("/v1/assistant/whatsapp", headers=plain).json() == empty
    expired = make_member(status="expired", valid_until=date(2020, 1, 1), joined_on=date(2019, 1, 1))
    assert client.get("/v1/assistant/whatsapp", headers=expired["headers"]).json() == empty

    m = make_member(name="Rahim Uddin")
    body = client.get("/v1/assistant/whatsapp", headers=m["headers"]).json()
    assert [n["label"] for n in body["numbers"]] == ["Membership", "General support"]
    first = body["numbers"][0]
    assert first["number"] == "8801712345678" and first["link"].startswith("https://wa.me/8801712345678?text=")
    assert body["text"] == f"Hello DCAB, I am Test member (member {m['member_no']}). I need help with: "
    assert unquote(first["link"].split("?text=")[1]) == body["text"]

    bn = client.get("/v1/assistant/whatsapp?lang=bn", headers=m["headers"]).json()
    assert "সদস্য নং" in bn["text"] and bn["numbers"][0]["link"].startswith("https://wa.me/8801712345678?text=")

    _, _, staff = signed_in("finance")
    assert "(DCAB staff)" in client.get("/v1/assistant/whatsapp", headers=staff).json()["text"]
    assert client.get("/v1/assistant/whatsapp?lang=xx", headers=staff).status_code == 422


def test_no_numbers_set_means_no_button(client, make_member, monkeypatch):
    from app.api import assistant
    m = make_member()
    monkeypatch.setattr(assistant, "get_setting", lambda db, key: None)
    assert client.get("/v1/assistant/whatsapp", headers=m["headers"]).json() == {"numbers": [], "text": ""}
    monkeypatch.setattr(assistant, "get_setting", lambda db, key: "broken value")
    assert client.get("/v1/assistant/whatsapp", headers=m["headers"]).json() == {"numbers": [], "text": ""}


# --- AI-written answers -------------------------------------------------------------------------------------------

@pytest.fixture()
def providers(monkeypatch):
    """Two providers; each reply depends on whether the classifier or the answer prompt is asking."""
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [
        {"name": "claude", "model": "claude-opus-5-5", "api_key": "k1"},
        {"name": "groq", "model": "llama-3.3-70b-versatile", "api_key": "k2"}])
    seen = []

    def fake_call(p, system, user, max_tokens=2000):
        kind = "answer" if system.startswith("You are the website assistant") else "route"
        seen.append((p["name"], kind, system))
        return fake_call.replies.get((p["name"], kind))
    fake_call.replies = {}
    monkeypatch.setattr(llm_service, "call", fake_call)
    return fake_call, seen


OTHER = '{"topic": "other", "query": ""}'


def test_ai_writes_the_answer_from_dcab_facts(client, db, providers):
    fake, seen = providers
    fake.replies = {("claude", "route"): OTHER, ("claude", "answer"): "DCAB brings data centre people together."}
    before = unanswered(db)
    body = ask(client, "zzqx why should a data centre engineer care")
    assert body["topic"] == assistant_service.AI_TOPIC and body["answer"] == "DCAB brings data centre people together."
    assert body["blocks"][0] == {"type": "text", "title": "AI", "text": "DCAB brings data centre people together.",
                                 "items": None, "actions": None, "code": None, "token": None}
    assert {"label": "Contact page", "kind": "link", "value": "/contact"} in body["blocks"][1]["actions"]
    assert unanswered(db) == before  # answered, not stored
    system = next(s for name, kind, s in seen if kind == "answer")
    assert "ONLY the DCAB facts" in system and "[Leadership]" in system and "[Contact]" in system


def test_language_choice_reaches_the_prompt(client, providers):
    fake, seen = providers
    fake.replies = {("claude", "route"): OTHER, ("claude", "answer"): "ডিসিএবি একটি সংগঠন।"}
    assert ask(client, "zzqx আকাশের রং কী", lang="bn")["answer"] == "ডিসিএবি একটি সংগঠন।"
    assert "Reply in Bangla" in [s for _, kind, s in seen if kind == "answer"][-1]
    ask(client, "zzqx what is this", lang="en")
    assert "Reply in English." in [s for _, kind, s in seen if kind == "answer"][-1]


def test_no_answer_json_or_failure_falls_back_and_stores_the_question(client, db, providers):
    fake, _ = providers
    for replies in ({("claude", "route"): OTHER, ("claude", "answer"): "NO_ANSWER"},
                    {("claude", "route"): OTHER, ("claude", "answer"): '{"topic": "events"}', ("groq", "answer"): ""},
                    {("claude", "route"): OTHER}):
        fake.replies = replies
        before = unanswered(db)
        body = ask(client, "zzqx weather in dhaka tomorrow")
        assert body["answer"] == assistant_service.FALLBACK and body["topic"] is None
        assert unanswered(db) == before + 1


def test_failover_to_the_second_provider_for_the_answer(client, providers):
    fake, seen = providers
    fake.replies = {("claude", "route"): OTHER, ("groq", "answer"): "Groq wrote this from the facts."}
    assert ask(client, "zzqx tell me something")["answer"] == "Groq wrote this from the facts."
    assert [(n, k) for n, k, _ in seen] == [("claude", "route"), ("claude", "answer"), ("groq", "answer")]


def test_bangla_fallback_and_classifier_prose_still_hidden(client, providers):
    fake, _ = providers
    fake.replies = {("claude", "route"): "The fee is 999 taka.", ("groq", "route"): '{"topic": "made_up"}'}
    body = ask(client, "zzqx something odd", lang="bn")
    assert body["answer"] == assistant_service.FALLBACK_BN and "999" not in str(body)


def test_ai_off_keeps_the_old_fallback(client, monkeypatch):
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [])
    assert ask(client, "zzqx weather")["answer"] == assistant_service.FALLBACK
    assert client.post("/v1/assistant/ask", json={"question": "hi", "lang": "fr"}).status_code == 422


def test_facts_come_from_the_database_builders(db):
    f = agent_service.facts(db, "https://api.example")
    assert f.startswith("[About DCAB]") and "[Membership types and fees]" in f and len(f) <= agent_service.MAX_FACTS
    assert "[Member benefits]" in f


def test_ai_routed_topic_gets_an_ai_answer_with_the_topic_cards(client, providers):
    fake, seen = providers
    fake.replies = {("claude", "route"): '{"topic": "fees", "query": ""}',
                    ("claude", "answer"): "Operators in any city can join; the fees are listed below."}
    body = ask(client, "zzqx would an operator in chattogram gain anything")
    assert body["topic"] == "Membership types and fees"
    assert body["blocks"][0]["title"] == "AI" and body["answer"].startswith("Operators in any city")
    assert any(b["type"] == "cards" for b in body["blocks"])  # the topic's cards stay
    system = next(s for _, kind, s in seen if kind == "answer")
    assert "[Membership types and fees] Membership types and fees:" in system


def test_ai_routed_topic_without_an_ai_answer_keeps_the_database_answer(client, providers):
    fake, _ = providers
    fake.replies = {("claude", "route"): '{"topic": "fees", "query": ""}', ("claude", "answer"): "NO_ANSWER"}
    body = ask(client, "zzqx would an operator in chattogram gain anything")
    assert body["answer"].startswith("Membership types and fees:") and body["blocks"][0].get("title") is None


def test_keyword_questions_never_reach_the_ai(client, providers):
    _, seen = providers
    assert ask(client, "membership fees")["topic"] is not None and seen == []


# --- BE-24: members' mobile numbers on the admin members list --------------------------------------------------------

def test_admin_member_list_has_the_mobile_number_for_staff_only(client, db, signed_in, make_member):
    m = make_member()
    db.execute(text("UPDATE dcab.users SET phone = '+8801712000111' WHERE id = :u"), {"u": m["user_id"]})
    _, _, fin = signed_in("finance")  # finance may view members (BE-18 defaults)
    rows = client.get(f"/v1/admin/members?q={m['member_no']}", headers=fin).json()["items"]
    assert [r["phone"] for r in rows] == ["+8801712000111"]
    assert client.get("/v1/admin/members", headers=m["headers"]).status_code == 403
    assert client.get("/v1/admin/members").status_code == 401
