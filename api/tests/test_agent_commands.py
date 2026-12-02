"""BE-19 (specs/backend/19_agent_site_and_commands.md): the assistant answers from the website's own information
too, and carries out a super admin's commands through this API with their session, every change only after
Confirm. On staging, rolled back; no AI provider is called (a scripted fake stands in)."""
import json
import secrets

import pytest
from sqlalchemy import text

from app.core import cache
from app.services import assistant_service, command_service, llm_service


def ask(client, q, headers=None):
    r = client.post("/v1/assistant/ask", json={"question": q}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def cards(body):
    return [c for b in body["blocks"] if b["type"] == "cards" for c in b["items"]]


def blocks(body, kind):
    return [b for b in body["blocks"] if b["type"] == kind]


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture()
def script(monkeypatch):
    """A fake provider that answers the planner from a list of replies, and records every prompt."""
    replies, seen = [], []
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [
        {"name": "groq", "model": "test", "api_key": "k"}])

    def fake_call(p, system, user, max_tokens=2000):
        seen.append({"system": system, "user": user})
        if system.startswith("You are the operations agent"):
            return replies.pop(0) if replies else '{"action": "done", "say": "finished"}'
        return '{"topic": "other", "query": ""}'
    monkeypatch.setattr(llm_service, "call", fake_call)
    return replies, seen


def planner_calls(seen):
    return [s for s in seen if s["system"].startswith("You are the operations agent")]


# --- 1. website information ---------------------------------------------------------------------------------------

def test_about_page_from_rows(client, db):
    word = f"Zeta{secrets.token_hex(3)}"
    db.execute(text("""INSERT INTO dcab.pages (slug, title, summary, body_markdown, status, published_at)
                       VALUES ('about', 'About the association', :s, '# Hello', 'published', now() - interval '1 day')
                       ON CONFLICT (slug) DO UPDATE SET summary = EXCLUDED.summary, status = 'published',
                         published_at = now() - interval '1 day'"""), {"s": f"DCAB summary {word}."})
    body = ask(client, "tell me about the mission of the association")
    assert body["topic"] == "About DCAB" and word in body["answer"]


def test_news_from_rows(client, db):
    slug = f"agent-news-{secrets.token_hex(3)}"
    db.execute(text("""INSERT INTO dcab.posts (slug, kind, title, summary, status, published_at, is_pinned)
                       VALUES (:s, 'notice', 'Agent test notice', 'Short notice text', 'published', now(), true)"""),
               {"s": slug})
    body = ask(client, "latest notice")
    assert body["topic"] == "News and notices"
    assert any(c["title"] == "Agent test notice" and c["href"] == f"/news/{slug}" for c in cards(body))


def test_cab_and_bitpfc_from_rows(client, db):
    word = f"Omega{secrets.token_hex(3)}"
    db.execute(text("UPDATE dcab.partner_organizations SET short_text = :t WHERE slug = 'cab'"),
               {"t": f"Cloud people {word} together."})
    body = ask(client, "what is cab")
    assert body["topic"] == "CAB and BITPFC" and word in body["answer"]
    assert [c["href"] for c in cards(body)] == ["/cab"]  # only the one asked about


def test_contact_from_settings(client, signed_in):
    _, _, s = signed_in("super_admin")
    r = client.put("/v1/admin/site-settings/contact.email", json={"value": "agent-test@dcaban.org"}, headers=s)
    assert r.status_code == 200, r.text
    body = ask(client, "contact email")
    assert body["topic"] == "Contact" and "agent-test@dcaban.org" in body["answer"]


@pytest.mark.parametrize("q", ["how many members right now", "how many members are right now", "কতজন সদস্য আছে"])
def test_member_count_questions_answer_from_the_database(client, db, q):
    active = db.execute(text("SELECT count(*) FROM dcab.members WHERE status = 'active'")).scalar_one()
    body = ask(client, q)
    assert body["topic"] == "Member directory" and f"DCAB has {active} active members" in body["answer"]


def _listed(db):
    active = db.execute(text("SELECT count(*) FROM dcab.members WHERE status = 'active'")).scalar_one()
    names = db.execute(text("SELECT full_name FROM dcab.member_directory_v ORDER BY full_name, id")).scalars().all()
    return active, names


@pytest.mark.parametrize("q", ["show the member list", "give me the list of members", "member names"])
def test_member_list_questions_list_the_directory_names(client, db, q):
    active, names = _listed(db)
    body = ask(client, q)
    assert body["topic"] == "Member directory" and "Ask me to find" not in body["answer"]
    if names:
        assert body["answer"].startswith(f"Members in the public directory ({len(names)} of {active} active): ")
        assert names[0] in body["answer"]
    else:
        assert f"DCAB has {active} active members; none of them" in body["answer"]


def test_follow_up_continues_the_member_topic(client, db, monkeypatch):
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [])
    active, names = _listed(db)
    first = ask(client, "how many members right now")
    r = client.post("/v1/assistant/ask", json={"question": "name", "previous_topic": first["topic"]})
    assert r.status_code == 200 and r.json()["topic"] == "Member directory"
    assert (names[0] if names else f"DCAB has {active} active members") in r.json()["answer"]
    # without the context the same word is the short fallback; a random word after the topic is too
    assert ask(client, "name")["answer"] == assistant_service.FALLBACK
    r = client.post("/v1/assistant/ask", json={"question": "zzqxnobody", "previous_topic": "Member directory"})
    assert r.json()["answer"] == assistant_service.FALLBACK and r.json()["suggestions"] == []


@pytest.mark.parametrize("q,topic", [("membership fees", "Membership types and fees"),
                                     ("how to apply for membership", "How to apply"),
                                     ("how many events are coming", "Events")])
def test_member_words_do_not_steal_other_topics(client, db, monkeypatch, q, topic):
    monkeypatch.setattr(assistant_service, "active_answers", lambda db: [])  # built-in topics only
    assert ask(client, q)["topic"] == topic


def test_out_of_scope_keeps_the_short_message(client, db, monkeypatch):
    monkeypatch.setattr(llm_service, "providers", lambda db, require_enabled=True: [])
    body = ask(client, "what is the weather in paris today")
    assert body["answer"] == assistant_service.FALLBACK


# --- 2. super admin commands ------------------------------------------------------------------------------------

@pytest.mark.parametrize("role", [None, "member", "admin"])
def test_only_super_admin_reaches_the_command_agent(client, signed_in, script, role):
    _, seen = script
    headers = signed_in(role)[2] if role else {}
    ask(client, "show me pending applications and approve them", headers)
    assert planner_calls(seen) == []


def test_not_command_gets_the_normal_answer(client, signed_in, script):
    replies, seen = script
    _, _, s = signed_in("super_admin")
    replies.append('{"action": "not_command"}')
    body = ask(client, "membership fees", s)
    assert body["topic"] != "Super admin agent" and not blocks(body, "confirm") and len(planner_calls(seen)) == 1


def test_model_text_without_a_lookup_is_never_shown(client, signed_in, script):
    replies, _ = script
    _, _, s = signed_in("super_admin")
    replies.append('{"action": "done", "say": "Paris is the capital of France."}')
    body = ask(client, "membership fees", s)
    assert "Paris" not in str(body) and body["topic"] is not None and not blocks(body, "confirm")


def test_lookup_runs_and_reaches_the_model(client, signed_in, script):
    replies, seen = script
    _, _, s = signed_in("super_admin")
    fid, femail, _ = signed_in("finance")
    replies += [json.dumps({"action": "call", "method": "GET", "path": "/v1/admin/users", "query": {"q": femail},
                            "say": "Find the account"}),
                '{"action": "done", "say": "Found one finance account."}']
    body = ask(client, f"which role does {femail} have?", s)
    data = blocks(body, "data")
    assert data and femail in data[0]["code"]
    calls = planner_calls(seen)
    assert len(calls) == 2 and "status 200" in calls[1]["user"] and femail in calls[1]["user"]
    assert body["answer"] == "Found one finance account."
    assert "GET /v1/admin/users" in calls[0]["system"]  # the operations list comes from the API's own routes


def test_change_waits_for_confirm_then_runs_as_the_super_admin(client, db, signed_in, script):
    replies, _ = script
    sid, _, s = signed_in("super_admin")
    fid, _, _ = signed_in("finance")
    replies += [json.dumps({"action": "call", "method": "PATCH", "path": f"/v1/admin/users/{fid}/role",
                            "body": {"role": "content_editor"}, "say": "Make them a content editor"}),
                '{"action": "done", "say": "The role is changed."}']
    body = ask(client, f"make user {fid} a content editor", s)
    card = blocks(body, "confirm")[0]
    assert card["text"] == f"PATCH /v1/admin/users/{fid}/role" and json.loads(card["code"]) == {"role": "content_editor"}
    role = lambda: db.execute(text("SELECT role FROM dcab.users WHERE id = :u"), {"u": fid}).scalar_one()  # noqa: E731
    assert role() == "finance"  # nothing changes before Confirm

    # another super admin cannot use this card; a changed token is refused
    _, _, s2 = signed_in("super_admin")
    assert client.post("/v1/assistant/command/confirm", json={"token": card["token"]}, headers=s2).status_code == 403
    bad = card["token"][:-6] + ("A" * 6 if not card["token"].endswith("AAAAAA") else "B" * 6)
    assert client.post("/v1/assistant/command/confirm", json={"token": bad}, headers=s).status_code == 409
    _, _, a = signed_in("admin")
    assert client.post("/v1/assistant/command/confirm", json={"token": card["token"]}, headers=a).status_code == 403

    r = client.post("/v1/assistant/command/confirm", json={"token": card["token"]}, headers=s)
    assert r.status_code == 200, r.text
    assert role() == "content_editor"
    assert r.json()["answer"] == "The role is changed."
    actor = db.execute(text("""SELECT actor_user_id FROM dcab.audit_logs WHERE action = 'user.role_changed'
                               AND entity_id = :u"""), {"u": fid}).scalar_one()
    assert str(actor) == sid
    again = client.post("/v1/assistant/command/confirm", json={"token": card["token"]}, headers=s)
    assert again.status_code == 409 and again.json()["error"]["code"] == "confirm_used"


def test_refused_operations(client, signed_in, script):
    replies, seen = script
    _, _, s = signed_in("super_admin")
    replies += ['{"action": "call", "method": "POST", "path": "/v1/auth/password/change", "body": {}}',
                '{"action": "done", "say": "I cannot do that."}']
    body = ask(client, "change my password", s)
    assert not blocks(body, "confirm") and body["answer"] == "I cannot do that."
    assert "refused" in planner_calls(seen)[1]["user"]
    assert not command_service.allowed("POST", "/v1/admin/media")                    # an upload
    assert not command_service.allowed("GET", "/v1/admin/reports/revenue.csv")       # a file download
    assert not command_service.allowed("GET", "/v1/admin/users/../../auth/me")
    assert command_service.allowed("GET", "/v1/admin/applications")


def test_parse_step():
    p = command_service.parse_step
    assert p('```json\n{"action": "done", "say": "ok"}\n```') == {"action": "done", "say": "ok"}
    assert p('{"action": "call", "method": "delete", "path": "/v1/admin/x"}') is None
    assert p("no json") is None and p(None) is None
    step = p('{"action": "call", "method": "get", "path": "/v1/admin/users?q=x", "body": {"a": 1}}')
    assert step["method"] == "GET" and step["path"] == "/v1/admin/users" and step["body"] is None
