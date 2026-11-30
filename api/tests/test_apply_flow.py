"""BE-15 apply flow (specs/backend/15_apply_flow.md), rolled back."""
from sqlalchemy import text

from test_applications_applicant import complete, create, upload
from conftest import make_image


def _docs(db, code, kinds):
    db.execute(text("UPDATE dcab.membership_categories SET required_document_kinds = CAST(:k AS text[]) WHERE code = :c"),
               {"k": kinds, "c": code})


def test_checklist_is_read_only_and_private(client, db, signed_in):
    _, _, h = signed_in("member")
    a = create(client, h)
    r = client.get(f"/v1/applications/{a['id']}/eligibility", headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert "Upload a recent photo of yourself." in out["missing"]
    req = db.execute(text("SELECT required_document_kinds FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    assert out["required_documents"] == list(req)
    assert client.get("/v1/applications/mine", headers=h).json()["status"] == "draft"
    _, _, other = signed_in("member")
    assert client.get(f"/v1/applications/{a['id']}/eligibility", headers=other).status_code == 404


def test_admin_set_documents_decide_eligibility(client, db, signed_in):
    _docs(db, "general", ["photo", "trade_license"])
    _, _, h = signed_in("member")
    a = create(client, h)
    upload(client, h, a["id"], "photo", make_image(), "me.jpg", "image/jpeg")
    missing = client.get(f"/v1/applications/{a['id']}/eligibility", headers=h).json()["missing"]
    assert missing == ["Upload your trade licence."]  # national ID is not asked for by this type
    assert upload(client, h, a["id"], "trade_license").status_code == 201
    assert client.get(f"/v1/applications/{a['id']}/eligibility", headers=h).json()["missing"] == []
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text


def test_failed_check_can_be_fixed_and_resubmitted(client, db, signed_in):
    _, _, h = signed_in("member")
    a = create(client, h)
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 422 and r.json()["error"]["details"]["missing"]
    assert client.get("/v1/applications/mine", headers=h).json()["status"] == "eligibility_failed"
    r = client.patch(f"/v1/applications/{a['id']}", json={"city": "Sylhet"}, headers=h)
    assert r.status_code == 200 and r.json()["city"] == "Sylhet"
    complete(client, h, a["id"])
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] in ("payment_pending", "under_review")


def test_public_categories_list_required_documents(client, db):
    rows = {c["code"]: c for c in client.get("/v1/membership/categories").json()}
    req = db.execute(text("SELECT required_document_kinds FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    assert rows["general"]["required_document_kinds"] == list(req)


def _picture(fmt):
    import io

    from PIL import Image
    out = io.BytesIO()
    img = Image.new("RGBA" if fmt == "GIF" else "RGB", (40, 30), (200, 40, 40))
    if fmt == "MPO":  # how many Android phone cameras save photos
        img.save(out, "MPO", save_all=True, append_images=[Image.new("RGB", (40, 30))])
    else:
        img.save(out, fmt)
    return out.getvalue()


def test_documents_accept_phone_and_other_pictures(client, db, signed_in, _temporary_storage):
    _, _, h = signed_in("member")
    a = create(client, h)
    for fmt, kind in (("MPO", "national_id"), ("WEBP", "photo"), ("GIF", "other"), ("BMP", "passport"),
                      ("TIFF", "student_id")):
        r = upload(client, h, a["id"], kind, _picture(fmt), f"x.{fmt.lower()}", "image/" + fmt.lower())
        assert r.status_code == 201, (fmt, r.text)
        assert r.json()["content_type"] in ("image/jpeg", "image/png")
    missing = client.get(f"/v1/applications/{a['id']}/eligibility", headers=h).json()["missing"]
    assert "Upload a photo of your national ID card." not in missing


def test_unreadable_files_get_a_clear_message(client, signed_in):
    from conftest import make_pdf
    _, _, h = signed_in("member")
    a = create(client, h)
    heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 200
    r = upload(client, h, a["id"], "national_id", heic, "IMG_1.HEIC", "image/heic")
    assert r.status_code == 415 and "HEIC" in r.json()["error"]["message"]
    r = upload(client, h, a["id"], "national_id", make_pdf(b"<< /S /J#61vaScript >>"), "nid.pdf")
    assert r.status_code == 415 and "scripts" in r.json()["error"]["message"]
    r = upload(client, h, a["id"], "national_id", b"hello, I am text", "nid.txt", "text/plain")
    assert r.status_code == 415 and "PDF or a picture" in r.json()["error"]["message"]


def test_scanned_pdf_with_js_bytes_in_image_data_is_accepted(client, db, signed_in, _temporary_storage):
    """A scanned NID PDF often holds the bytes "/JS" by chance inside a compressed image stream."""
    from conftest import make_pdf
    _, _, h = signed_in("member")
    a = create(client, h)
    scan = make_pdf(b"3 0 obj << /Length 20 /Filter /FlateDecode >> stream\n\x01/JS \x02/Launch\x03\nendstream endobj\n")
    r = upload(client, h, a["id"], "national_id", scan, "nid_card.pdf")
    assert r.status_code == 201, r.text
    key = db.execute(text("SELECT storage_key FROM dcab.application_documents WHERE id = :d"),
                     {"d": r.json()["id"]}).scalar_one()
    assert (_temporary_storage / key).read_bytes() == scan  # unchanged


def test_pdf_script_is_switched_off_not_refused(client, db, signed_in, _temporary_storage):
    from conftest import make_pdf
    _, _, h = signed_in("member")
    a = create(client, h)
    pdf = make_pdf(b"4 0 obj << /S /JavaScript /JS (app.alert(1)) /Type /EmbeddedFile >> endobj\n")
    r = upload(client, h, a["id"], "national_id", pdf, "nid_card.pdf")
    assert r.status_code == 201, r.text
    key = db.execute(text("SELECT storage_key FROM dcab.application_documents WHERE id = :d"),
                     {"d": r.json()["id"]}).scalar_one()
    stored = (_temporary_storage / key).read_bytes()
    assert len(stored) == len(pdf) and b"/JavaScript" not in stored and b"/JS " not in stored
    assert b"/EmbeddedFile " not in stored and b"/JavaScripX" in stored
