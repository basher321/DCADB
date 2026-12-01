"""BE-12 super admin settings (specs/backend/12_super_admin_settings.md): Claude assistant keys, the
certificate signature, public brand settings, and the optional Claude answer in the assistant chat.
On staging, rolled back; Claude is never called (fakes stand in for the Anthropic client)."""
import io
import types
import uuid

import pytest
from sqlalchemy import text

from app.services import assistant_service, certificate_pdf, llm_service
from conftest import make_image

KEY = "sk-ant-test-" + "x" * 40


def test_llm_settings_super_admin_only_and_key_never_returned(client, db, signed_in):
    _, _, admin = signed_in("admin")
    assert client.put("/v1/admin/settings/llm.enabled", json={"value": "true"}, headers=admin).status_code == 403
    _, _, h = signed_in("super_admin")
    assert client.put("/v1/admin/settings/llm.enabled", json={"value": "maybe"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/llm.api_key", json={"value": "not-a-key"}, headers=h).status_code == 422
    assert client.put("/v1/admin/settings/llm.model", json={"value": "gpt-4"}, headers=h).status_code == 422
    r = client.put("/v1/admin/settings/llm.api_key", json={"value": KEY}, headers=h)
    assert r.status_code == 200 and r.json() == {"key": "llm.api_key", "is_set": True, "value": None}
    assert client.put("/v1/admin/settings/llm.model", json={"value": "claude-opus-5-5"}, headers=h).status_code == 200
    listed = client.get("/v1/admin/settings", headers=h)
    assert KEY not in listed.text
    row = {s["key"]: s for s in listed.json()}["llm.api_key"]
    assert row["secret"] is True and row["is_set"] is True and row["value"] is None
    assert db.execute(text("SELECT is_secret FROM dcab.integration_settings WHERE key = 'llm.api_key'")).scalar_one()


def test_signature_upload_private_and_on_certificates(client, db, signed_in):
    _, _, admin = signed_in("admin")
    png = make_image("PNG", size=(300, 100))
    files = {"file": ("sign.png", png, "image/png")}
    assert client.post("/v1/admin/settings/signature", files=files, headers=admin).status_code == 403
    _, _, h = signed_in("super_admin")
    assert client.get("/v1/admin/settings/signature", headers=h).status_code in (200, 404)
    r = client.post("/v1/admin/settings/signature", files={"file": ("sign.png", png, "image/png")}, headers=h)
    assert r.status_code == 200 and r.json()["is_set"] is True
    got = client.get("/v1/admin/settings/signature", headers=h)
    assert got.status_code == 200 and got.headers["content-type"].startswith("image/")
    assert client.put("/v1/admin/settings/brand.signature_key", json={"value": "x"}, headers=h).status_code == 404
    assert client.put("/v1/admin/settings/brand.signatory_name", json={"value": "Test President"},
                      headers=h).status_code == 200
    pdf_bad = client.post("/v1/admin/settings/signature", files={"file": ("x.pdf", b"%PDF-1.4 x", "application/pdf")},
                          headers=h)
    assert pdf_bad.status_code == 415
    from app.services.certificate_service import _signature
    sig = _signature(db)
    assert sig["signatory_name"] == "Test President" and sig["signature_path"].is_file()
    base = {"title": "Test", "recipient_name": "Test Person", "issued_on": "1 January 2031",
            "certificate_no": "CERT-2031-00001", "verify_url": "https://dcaban.org/v/x", "revoked": False}
    plain = certificate_pdf.build(base)
    signed = certificate_pdf.build({**base, **sig})
    assert signed.count(b"/Subtype /Image") > plain.count(b"/Subtype /Image")


def test_brand_site_settings(client, signed_in):
    _, _, h = signed_in("admin")
    media = f"/v1/media/{uuid.uuid4()}"
    assert client.put("/v1/admin/site-settings/brand.logo_url", json={"value": media}, headers=h).status_code == 200
    assert client.put("/v1/admin/site-settings/brand.favicon_url", json={"value": "javascript:alert(1)"},
                      headers=h).status_code == 422
    r = client.put("/v1/admin/site-settings/brand.primary_color", json={"value": "#F47B20"}, headers=h)
    assert r.status_code == 200 and r.json()["value"] == "#f47b20"
    assert client.put("/v1/admin/site-settings/brand.accent_color", json={"value": "orange"},
                      headers=h).status_code == 422
    public = client.get("/v1/settings/public").json()
    assert public["brand.logo_url"] == media and public["brand.primary_color"] == "#f47b20"


def test_partner_organization_logos(client, signed_in):
    """The /cab and /bitpfc logos are set on the Settings page and are public."""
    _, _, h = signed_in("admin")
    cab, bitpfc = f"/v1/media/{uuid.uuid4()}", "https://example.org/bitpfc-logo.png"
    assert client.put("/v1/admin/site-settings/brand.cab_logo_url", json={"value": cab}, headers=h).status_code == 200
    assert client.put("/v1/admin/site-settings/brand.bitpfc_logo_url", json={"value": bitpfc},
                      headers=h).status_code == 200
    assert client.put("/v1/admin/site-settings/brand.cab_logo_url", json={"value": "javascript:alert(1)"},
                      headers=h).status_code == 422
    public = client.get("/v1/settings/public").json()
    assert public["brand.cab_logo_url"] == cab and public["brand.bitpfc_logo_url"] == bitpfc
    _, _, member = signed_in("member")
    assert client.put("/v1/admin/site-settings/brand.cab_logo_url", json={"value": ""},
                      headers=member).status_code == 403


def test_assistant_never_shows_model_text(client, db, monkeypatch):
    """BE-16: a provider only picks the topic; the answer is database data, never the model's words."""
    calls = []

    def fake_classify(db_, question, topics):
        calls.append(question)
        return None
    monkeypatch.setattr(llm_service, "classify", fake_classify)
    body = client.post("/v1/assistant/ask", json={"question": "zzqx parking near the office?"}).json()
    assert body["answer"] == assistant_service.FALLBACK and body["topic"] is None and calls
    n = len(calls)
    assert client.post("/v1/assistant/ask", json={"question": "fees"}).json()["topic"] == "Membership fees"
    assert len(calls) == n  # keyword answers never go to a provider


class FakeClient:
    last = {}
    behaviour = "ok"

    def __init__(self, api_key, timeout, max_retries):
        FakeClient.last = {"api_key": api_key, "timeout": timeout}
        self.messages = types.SimpleNamespace(create=self._create)
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self._create))

    def _create(self, **kw):
        FakeClient.last.update(kw)
        if FakeClient.behaviour == "down":
            import anthropic
            raise anthropic.APIConnectionError.__new__(anthropic.APIConnectionError)
        stop = "refusal" if FakeClient.behaviour == "refusal" else "end_turn"
        return types.SimpleNamespace(stop_reason=stop, content=[types.SimpleNamespace(type="text", text=" Hello. ")])


@pytest.fixture()
def fake_anthropic(monkeypatch):
    FakeClient.behaviour = "ok"
    monkeypatch.setattr(llm_service.anthropic, "Anthropic", FakeClient)
    return FakeClient


def test_complete_request_shape_and_failures(fake_anthropic):
    cfg = {"model": "claude-opus-5-5", "api_key": KEY}
    assert llm_service.complete(cfg, "facts", "question?") == "Hello."
    sent = fake_anthropic.last
    assert sent["model"] == "claude-opus-5-5" and sent["fallbacks"] == "default"
    assert sent["betas"] == ["server-side-fallback-2026-07-01"] and sent["output_config"] == {"effort": "low"}
    assert sent["messages"] == [{"role": "user", "content": "question?"}] and "facts" in sent["system"]
    assert sent["timeout"] == llm_service.TIMEOUT_SECONDS
    assert llm_service.complete({"model": "claude-haiku-4-5", "api_key": KEY}, "f", "q") == "Hello."
    assert "fallbacks" not in fake_anthropic.last and "output_config" not in fake_anthropic.last
    fake_anthropic.behaviour = "refusal"
    assert llm_service.complete(cfg, "f", "q") is None
    fake_anthropic.behaviour = "down"
    assert llm_service.complete(cfg, "f", "q") is None


def test_llm_test_endpoint(client, signed_in, monkeypatch):
    _, _, h = signed_in("super_admin")
    client.put("/v1/admin/settings/llm.api_key", json={"value": None}, headers=h)
    for k in ("llm.openai_api_key", "llm.groq_api_key", "llm.gemini_api_key"):
        client.put(f"/v1/admin/settings/{k}", json={"value": None}, headers=h)
    assert client.post("/v1/admin/settings/llm/test", headers=h).status_code == 409
    client.put("/v1/admin/settings/llm.api_key", json={"value": KEY}, headers=h)
    monkeypatch.setattr(llm_service, "complete", lambda cfg, facts, q: "DCAB is an association.")
    r = client.post("/v1/admin/settings/llm/test", headers=h)
    assert r.status_code == 200 and r.json()["answer"] == "DCAB is an association."
    assert [x["provider"] for x in r.json()["results"]] == ["claude"] and r.json()["results"][0]["ok"] is True
    monkeypatch.setattr(llm_service, "complete", lambda cfg, facts, q: None)
    assert client.post("/v1/admin/settings/llm/test", headers=h).status_code == 502
