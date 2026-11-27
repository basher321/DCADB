"""BE-01 public API tests (specs/api/01_public_api.md), against staging sample data."""
from sqlalchemy import text

PRIVATE_KEYS = {"email", "phone", "user_id", "member_id", "author_id", "uploaded_by", "created_by",
                "updated_by", "online_url", "member_no", "bio_private", "password_hash"}


def assert_no_private(obj):
    if isinstance(obj, dict):
        leaked = PRIVATE_KEYS & set(obj)
        assert not leaked, f"private fields exposed: {leaked}"
        for v in obj.values():
            assert_no_private(v)
    elif isinstance(obj, list):
        for v in obj:
            assert_no_private(v)


def test_health(client):
    r = client.get("/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_settings_have_home_blocks(client):
    s = client.get("/v1/public/settings").json()
    assert len(s["home.member_benefits"]) == 6
    assert len(s["home.portals"]) == 3
    assert s["contact"]["address"] == "Dhaka, Bangladesh"


def test_home_sections(client):
    h = client.get("/v1/public/home").json()
    assert len(h["slides"]) == 4 and all(x["media_url"].startswith("https://") for x in h["slides"])
    assert len(h["latest_updates"]) == 4 and all(x["poster_url"] for x in h["latest_updates"])
    assert 1 <= len(h["notices"]) <= 5
    assert 1 <= len(h["upcoming_events"]) <= 3
    assert h["stats"]["active_members"] > 9000
    # settings hold the association's own public contact details, not personal data
    assert_no_private({k: v for k, v in h.items() if k != "settings"})


def test_categories(client):
    cats = client.get("/v1/public/categories").json()
    assert [c["code"] for c in cats] == ["student", "professional", "life", "general"]
    assert {c["code"]: c["fee_poisha"] for c in cats}["life"] == 2500000


def test_directory_search_and_privacy(client):
    all_ = client.get("/v1/public/directory?limit=5").json()
    assert 9000 <= all_["total"] <= 9700 and len(all_["items"]) == 5
    r = client.get("/v1/public/directory", params={"q": "rahman", "limit": 50}).json()
    assert r["total"] > 0
    for m in r["items"]:
        hay = " ".join(str(m[k] or "") for k in ("full_name", "profession", "organization", "city", "designation"))
        assert "rahman" in hay.lower()
    assert_no_private(r)
    d = client.get("/v1/public/directory", params={"division": "sylhet", "limit": 10}).json()
    assert all(m["division"] == "sylhet" for m in d["items"])
    # wildcard characters are searched literally
    assert client.get("/v1/public/directory", params={"q": "%"}).json()["total"] == 0


def test_directory_limits(client):
    assert client.get("/v1/public/directory?limit=1000").status_code == 422
    assert client.get("/v1/public/directory?division=Dhaka;drop").status_code == 422


def test_verify_member(client):
    v = client.get("/v1/public/verify/member/SAMPLE0000000000004321").json()
    assert v["member_no"].startswith("DCAB-") and "is_valid" in v
    assert_no_private({k: v[k] for k in v if k != "member_no"})
    assert client.get("/v1/public/verify/member/SAMPLE9999999999999999").status_code == 404
    assert client.get("/v1/public/verify/member/short").status_code == 404


def test_verify_certificate(client, db):
    code = db.execute(text("SELECT verify_code FROM dcab.certificates WHERE status = 'valid' LIMIT 1")).scalar_one()
    c = client.get(f"/v1/public/verify/certificate/{code}").json()
    assert c["is_valid"] is True and c["certificate_no"].startswith("CERT-")
    assert "user_id" not in c
    assert client.get("/v1/public/verify/certificate/AAAAAAAAAAAAAAAA").status_code == 404


def test_leadership_order(client):
    people = client.get("/v1/public/leadership").json()
    assert len(people) == 23
    ranks = [p["position_rank"] for p in people]
    assert ranks == sorted(ranks) and people[0]["position_label"] == "Founder & President"


def test_committees(client):
    cs = client.get("/v1/public/committees").json()
    kinds = {c["kind"] for c in cs}
    assert {"central", "sub", "divisional"} <= kinds
    assert not any(c["slug"] == "sample-central-2022" for c in cs)  # dissolved committee hidden
    assert_no_private(cs)


def test_about_page(client):
    p = client.get("/v1/public/pages/about").json()
    assert "## Vision" in p["body_markdown"]
    assert client.get("/v1/public/pages/no-such-page").status_code == 404
    assert client.get("/v1/public/pages/Bad_Slug").status_code == 422


def test_posts_hide_drafts_and_future(client, db):
    r = client.get("/v1/public/posts?limit=100").json()
    slugs = {p["slug"] for p in r["items"]}
    # drafts (17-24), archived (25-30) and posts still scheduled for later (12-16 were seeded a few days
    # ahead, so which of them are still in the future depends on today's date)
    hidden = set(db.execute(text("""SELECT slug FROM dcab.posts WHERE slug LIKE 'sample-post-%'
                                    AND (status <> 'published' OR published_at > now())""")).scalars())
    assert {f"sample-post-{n}" for n in range(17, 31)} <= hidden
    assert not (slugs & hidden)
    assert r["items"][0]["is_pinned"] is True
    notices = client.get("/v1/public/posts?kind=notice&limit=10").json()["items"]
    assert notices and all(p["kind"] == "notice" for p in notices)
    assert client.get("/v1/public/posts/sample-post-17").status_code == 404
    assert_no_private(r)


def test_events(client):
    up = client.get("/v1/public/events?when=upcoming&limit=50").json()["items"]
    starts = [e["starts_at"] for e in up]
    assert up and starts == sorted(starts)
    past = client.get("/v1/public/events?when=past&limit=5").json()["items"]
    assert past and all("online_url" not in e for e in up + past)
    e = client.get(f"/v1/public/events/{up[0]['slug']}").json()
    assert e["slug"] == up[0]["slug"]


def test_courses_gallery_publications_partners(client):
    assert len(client.get("/v1/public/courses").json()) == 30
    g = client.get("/v1/public/gallery?category=photos").json()
    assert g and all(x["category"] == "photos" for x in g)
    pubs = client.get("/v1/public/publications").json()
    assert len(pubs) == 12
    for p in pubs:
        assert (p["pdf_url"] is None) == (p["access"] == "members_only")
    assert len(client.get("/v1/public/partners").json()) == 12
    orgs = client.get("/v1/public/partner-organizations").json()
    assert {o["slug"] for o in orgs} >= {"cab", "bitpfc"}
    assert len(client.get("/v1/public/partner-organizations/bitpfc").json()["facts"]) == 3


def test_contact_form(client, db):
    body = {"name": "Test Visitor", "email": "visitor@example.com", "phone": "01712345678",
            "subject": "Question", "message": "Hello from the API test"}
    assert client.post("/v1/public/contact", json=body).status_code == 201
    row = db.execute(text("SELECT phone, ip::text FROM dcab.contact_messages WHERE email = 'visitor@example.com' "
                          "ORDER BY created_at DESC LIMIT 1")).one()
    assert row.phone == "+8801712345678" and row.ip.startswith("203.0.113.9")


def test_contact_validation_and_honeypot(client, db):
    bad = {"name": "X", "email": "nope", "subject": "Q", "message": "Hi"}
    assert client.post("/v1/public/contact", json=bad).status_code == 422
    bad_phone = {"name": "Visitor", "email": "v@example.com", "phone": "12345", "subject": "Q?", "message": "Hi"}
    assert client.post("/v1/public/contact", json=bad_phone).status_code == 422
    bot = {"name": "Bot Name", "email": "bot@example.com", "subject": "Spam", "message": "Buy", "website": "x"}
    assert client.post("/v1/public/contact", json=bot).status_code == 201
    n = db.execute(text("SELECT count(*) FROM dcab.contact_messages WHERE email = 'bot@example.com'")).scalar_one()
    assert n == 0


def test_contact_rate_limit(client):
    body = {"name": "Busy Visitor", "email": "busy@example.com", "subject": "Again", "message": "Hello"}
    codes = [client.post("/v1/public/contact", json=body).status_code for _ in range(6)]
    assert codes[:5] == [201] * 5 and codes[5] == 429
