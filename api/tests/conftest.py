"""API tests run ON THE SERVER against dcenter_staging (sample data from DB-09), started by
tools/test_api.py through api/tests/run_server_tests.py. Every test runs inside one database
transaction that is rolled back afterwards, so tests leave no trace even when an endpoint
commits (commits become savepoints)."""
import secrets
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import auth as auth_routes
from app.core import ratelimit, storage
from app.core.security import decrypt_link, hash_password, token_hash
from app.db import engine, get_db
from app.main import app


@pytest.fixture(autouse=True)
def _fresh_limits_and_no_mail(monkeypatch):
    """All tests share one client IP, so the in-memory limiter starts empty for each. The
    after-response mail task is switched off: TestClient would run it on its own connection,
    outside the rolled-back test transaction."""
    ratelimit.reset()
    monkeypatch.setattr(auth_routes, "send_queued_background", lambda: None)
    yield
    ratelimit.reset()


@pytest.fixture(autouse=True)
def _fresh_stats_cache():
    from app.api.public_members import reset_stats_cache
    reset_stats_cache()
    yield
    reset_stats_cache()


@pytest.fixture(autouse=True)
def _temporary_storage(tmp_path, monkeypatch):
    """Files written by tests go to a pytest tmp_path, never the real STORAGE_ROOT."""
    monkeypatch.setattr(storage, "_root", None)
    storage.set_root_for_tests(tmp_path / "storage")
    (tmp_path / "storage").mkdir()
    yield tmp_path / "storage"


@pytest.fixture()
def db():
    conn = engine.connect()
    outer = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        conn.close()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(app, client=("203.0.113.9", 50000))
    finally:
        app.dependency_overrides.clear()


PASSWORD = "Correct-Horse-42"


@pytest.fixture()
def make_user(db):
    """Insert a user directly (inside the test transaction). Returns (id, email, password)."""
    def make(role="member", status="active", password=PASSWORD, verified=True):
        email = f"u{secrets.token_hex(6)}@test.invalid"
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status,
                                                         email_verified_at, archived_at)
                                 VALUES (:e, 'Test Person', :h, :r, :s,
                                         CASE WHEN :v THEN now() END,
                                         CASE WHEN :s = 'archived' THEN now() END) RETURNING id"""),
                         {"e": email, "h": hash_password(password), "r": role, "s": status, "v": verified}).scalar_one()
        return str(uid), email, password
    return make


@pytest.fixture()
def link_token(db):
    """The one-time token of the newest queued email for a user: read from the encrypted
    payload.link_enc (test-only key), never from a readable column, and checked against the
    stored sha256. Exists only in this test's memory; the transaction is rolled back."""
    def get(user_id, template):
        enc = db.execute(text("""SELECT payload->>'link_enc' FROM dcab.outbound_messages
                                 WHERE user_id = :u AND template = :t ORDER BY created_at DESC, id LIMIT 1"""),
                         {"u": user_id, "t": template}).scalar_one()
        token = parse_qs(urlparse(decrypt_link(enc)).query)["token"][0]
        assert db.execute(text("SELECT 1 FROM dcab.auth_tokens WHERE token_hash = :h"),
                          {"h": token_hash(token)}).first(), "token hash not stored"
        return token
    return get


@pytest.fixture()
def signed_in(db):
    """Insert a user with this role and a live session directly (no login route, no argon2, no
    rate limit). Returns (id, email, headers with the session cookie)."""
    def make(role="member", status="active"):
        email = f"{role}{secrets.token_hex(6)}@test.invalid"
        uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status,
                                                         email_verified_at, archived_at)
                                 VALUES (:e, :n, '$argon2id$v=19$m=65536,t=3,p=4$dGVzdHNhbHQ$dGVzdGhhc2g',
                                         :r, :s, now(), CASE WHEN :s = 'archived' THEN now() END)
                                 RETURNING id"""),
                         {"e": email, "n": f"Test {role}", "r": role, "s": status}).scalar_one()
        token = secrets.token_urlsafe(32)
        db.execute(text("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at, last_seen_at)
                           VALUES (:u, :h, now() + interval '1 day', now())"""),
                   {"u": uid, "h": token_hash(token)})
        return str(uid), email, {"Cookie": f"dcab_session={token}"}
    return make


# --- sample files for BE-04 (made in memory) ----------------------------------------------------------------------

def make_pdf(extra: bytes = b"") -> bytes:
    return (b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            b"2 0 obj << /Type /Pages /Kids [] /Count 0 >> endobj\n" + extra +
            b"trailer << /Root 1 0 R >>\n%%EOF\n")


def make_image(fmt: str = "JPEG", gps: bool = False, size=(64, 48)) -> bytes:
    import io

    from PIL import Image
    img = Image.new("RGB", size, (30, 120, 200))
    out = io.BytesIO()
    if fmt == "JPEG":
        exif = Image.Exif()
        exif[0x010F] = "TestCamera"
        if gps:
            g = exif.get_ifd(0x8825)
            g[1] = "N"
            g[2] = (23.0, 48.0, 30.0)
        img.save(out, "JPEG", exif=exif.tobytes())
    else:
        img.save(out, "PNG")
    return out.getvalue()


@pytest.fixture()
def applicant(signed_in):
    """A signed-in active member account (no application yet): (id, headers)."""
    uid, _, headers = signed_in("member")
    return uid, headers


@pytest.fixture()
def make_member(db, signed_in):
    """A member made by SQL (user + member + active ID card + active period). Returns a dict with
    user_id, member_id, member_no, verify_code, headers."""
    from datetime import date

    from app.core.numbers import random_code

    def make(category="general", status="active", valid_until=None, visible=True, profession="Data centre engineer",
             name="Test Member", joined_on=date(2025, 1, 1)):
        uid, email, headers = signed_in("member")
        cat = db.execute(text("SELECT id, billing_period, fee_poisha FROM dcab.membership_categories WHERE code = :c"),
                         {"c": category}).mappings().one()
        if cat["billing_period"] == "one_time":
            valid_until = None
        elif valid_until is None:
            valid_until = date(2099, 12, 31)
        no = db.execute(text("SELECT dcab.next_member_no(2098)")).scalar_one()
        mid = db.execute(text("""INSERT INTO dcab.members (member_no, user_id, category_id, status, display_name,
                                     profession, organization_name, city, division, joined_on, valid_until,
                                     directory_visible, terminated_at)
                                 VALUES (:no, :u, :c, :s, :n, :p, 'Example Ltd', 'Dhaka', 'dhaka', :j, :v, :vis,
                                         CASE WHEN :s = 'terminated' THEN now() END) RETURNING id"""),
                         {"no": no, "u": uid, "c": cat["id"], "s": status, "n": name, "p": profession,
                          "j": joined_on, "v": valid_until, "vis": visible}).scalar_one()
        code = random_code(22)
        db.execute(text("INSERT INTO dcab.member_id_cards (member_id, verify_code, valid_until) VALUES (:m, :c, :v)"),
                   {"m": mid, "c": code, "v": valid_until})
        db.execute(text("""INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end,
                                                                fee_poisha, source, status)
                           VALUES (:m, :c, :s, :e, :f, 'import', 'active')"""),
                   {"m": mid, "c": cat["id"], "s": joined_on, "e": valid_until, "f": cat["fee_poisha"]})
        return {"user_id": uid, "email": email, "member_id": str(mid), "member_no": no, "verify_code": code,
                "headers": headers, "valid_until": valid_until}
    return make


# --- BE-06: SSLCommerz is never reached from tests ------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _no_gateway_network():
    """Every test starts with a transport that fails the test on any gateway request."""
    import httpx

    from app.integrations import sslcommerz

    def refuse(request):
        raise AssertionError(f"network call attempted: {request.url.host}")
    sslcommerz.set_transport(httpx.MockTransport(refuse))
    yield
    sslcommerz.set_transport(None)


class FakeGateway:
    """Documented SSLCommerz answers, served by an httpx.MockTransport. Records every request."""
    STORE_ID = "dcabtest0001"
    STORE_PASSWORD = "dcab-test-store-pass@ssl"

    def __init__(self):
        self.requests = []
        self.session = {"status": "SUCCESS", "GatewayPageURL": "https://sandbox.sslcommerz.com/EasyCheckOut/testcde",
                        "sessionkey": "TESTSESSIONKEY"}
        self.validations = {}  # val_id -> answer
        self.queries = {}      # tran_id -> answer
        self.refund_answer = {"APIConnect": "DONE", "status": "success", "refund_ref_id": "REF123456",
                              "bank_tran_id": "", "trans_id": ""}

    def handler(self, request):
        import httpx
        self.requests.append(request)
        assert request.url.host == "sandbox.sslcommerz.com", request.url.host
        path, q = request.url.path, dict(request.url.params)
        if path.endswith("/gwprocess/v4/api.php"):
            return httpx.Response(200, json=self.session)
        if path.endswith("/validationserverAPI.php"):
            return httpx.Response(200, json=self.validations.get(q.get("val_id"), {"status": "INVALID_TRANSACTION"}))
        if path.endswith("/merchantTransIDvalidationAPI.php"):
            if "refund_amount" in q:
                return httpx.Response(200, json=self.refund_answer)
            return httpx.Response(200, json=self.queries.get(q.get("tran_id"),
                                                             {"APIConnect": "DONE", "no_of_trans_found": 0,
                                                              "element": []}))
        return httpx.Response(404, json={})

    def valid(self, tran_id, amount_poisha, val_id="VAL0001", risk="0", amount_text=None, currency="BDT",
              card_type="BKash", card_brand="MOBILE BANKING", status="VALID"):
        from app.integrations.sslcommerz import poisha_to_str
        self.validations[val_id] = {"status": status, "tran_id": tran_id, "val_id": val_id,
                                    "amount": amount_text or poisha_to_str(amount_poisha),
                                    "store_amount": poisha_to_str(amount_poisha * 97 // 100), "currency": currency,
                                    "bank_tran_id": f"BANK{val_id}", "card_type": card_type, "card_brand": card_brand,
                                    "risk_level": risk, "risk_title": "Safe" if risk == "0" else "High",
                                    "APIConnect": "DONE"}
        return val_id


@pytest.fixture()
def gateway(monkeypatch):
    import httpx

    from app.core.config import GatewayConfig
    from app.integrations import sslcommerz
    from app.services import payment_service

    fake = FakeGateway()
    sslcommerz.set_transport(httpx.MockTransport(fake.handler))
    cfg = GatewayConfig(fake.STORE_ID, fake.STORE_PASSWORD, sandbox=True)
    monkeypatch.setattr(payment_service, "gateway_config", lambda db: cfg)
    return fake


@pytest.fixture()
def open_invoice(db, signed_in):
    """An open invoice (purpose other) for a new member account. Returns (invoice dict, headers, user id)."""
    def make(total=200000):
        uid, _, headers = signed_in("member")
        inv = db.execute(text("""INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha)
                                 VALUES (:u, 'other', 'Test invoice', :t) RETURNING id, invoice_no, total_poisha"""),
                         {"u": uid, "t": total}).mappings().one()
        return dict(inv), headers, uid
    return make


# --- BE-07: events and courses made by SQL inside the test transaction ---------------------------------------------

@pytest.fixture()
def make_event(db):
    import secrets as _s

    def make(*, audience="public", fee_member=0, fee_public=0, capacity=None, status="published", starts_in_hours=72,
             hours=3, mode="in_person", featured=False, title=None):
        slug = f"test-event-{_s.token_hex(5)}"
        row = db.execute(text("""
            INSERT INTO dcab.events (slug, title, summary, kind, audience, mode, venue_name, city, online_url,
                                     starts_at, ends_at, capacity, fee_member_poisha, fee_public_poisha, is_featured,
                                     status, published_at)
            VALUES (:slug, :title, 'A test event', 'seminar', :aud, :mode,
                    CASE WHEN :mode = 'online' THEN NULL ELSE 'Test Hall' END, 'Dhaka',
                    CASE WHEN :mode = 'in_person' THEN NULL ELSE 'https://meet.example/secret-room' END,
                    now() + make_interval(hours => :start), now() + make_interval(hours => :start + :h),
                    :cap, :fm, CASE WHEN :aud = 'public' THEN CAST(:fp AS bigint) END, :feat, :st,
                    CASE WHEN :st <> 'draft' THEN now() END)
            RETURNING id, slug, title"""),
            {"slug": slug, "title": title or f"Test event {slug[-10:]}", "aud": audience, "mode": mode,
             "start": starts_in_hours, "h": hours, "cap": capacity, "fm": fee_member, "fp": fee_public,
             "feat": featured, "st": status}).mappings().one()
        return dict(row)
    return make


@pytest.fixture()
def make_course(db):
    import secrets as _s

    def make(*, fee_member=0, fee_public=0, capacity=None, cpd=5, status="published"):
        slug = f"test-course-{_s.token_hex(5)}"
        row = db.execute(text("""
            INSERT INTO dcab.training_courses (slug, title, cpd_points, mode, starts_on, capacity, fee_member_poisha,
                                               fee_public_poisha, status, published_at)
            VALUES (:slug, :title, :cpd, 'online', (now() + interval '10 days')::date, :cap, :fm, :fp, :st,
                    CASE WHEN :st <> 'draft' THEN now() END)
            RETURNING id, slug, title"""),
            {"slug": slug, "title": f"Test course {slug[-10:]}", "cpd": cpd, "cap": capacity, "fm": fee_member,
             "fp": fee_public, "st": status}).mappings().one()
        return dict(row)
    return make


# --- BE-08: media rows with real files in the temporary storage ----------------------------------------------------

@pytest.fixture()
def make_media(db, signed_in, _temporary_storage):
    """Upload through the real media service as a content editor. Returns the media dict."""
    import io

    from app.core.auth import CurrentUser
    from app.services import media_service

    uid, email, _ = signed_in("content_editor")
    actor = CurrentUser(id=uid, email=email, full_name="Test editor", phone=None, role="content_editor",
                        status="active", email_verified_at=None, session_id="x")

    def make(data: bytes | None = None, name="file.jpg"):
        m = media_service.upload(db, actor=actor, fileobj=io.BytesIO(data if data is not None else make_image()),
                                 filename=name, alt_text="Alt text", ip=None)
        return {**m, "id": str(m["id"])}
    return make


def make_mp4(extra: int = 4000) -> bytes:
    """A small file with a real MP4 header (ftyp isom) followed by filler bytes."""
    return b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + bytes(range(256)) * (extra // 256 + 1)
