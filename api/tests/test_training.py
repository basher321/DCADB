"""BE-07 training enrolment, completion, CPD (rolled back)."""
from sqlalchemy import text


def test_enrol_free_paid_full(client, db, make_course, make_member, signed_in):
    m = make_member()
    free = make_course()
    r = client.post(f"/v1/training/{free['slug']}/enrol", headers=m["headers"])
    assert r.status_code == 201 and r.json()["status"] == "enrolled"
    assert client.post(f"/v1/training/{free['slug']}/enrol", headers=m["headers"]).status_code == 409
    paid = make_course(fee_member=20000, fee_public=40000)
    r = client.post(f"/v1/training/{paid['slug']}/enrol", headers=m["headers"]).json()
    assert r["status"] == "pending_payment" and r["fee_poisha"] == 20000
    assert db.execute(text("SELECT purpose FROM dcab.invoices WHERE id = :i"), {"i": r["invoice_id"]}).scalar_one() \
        == "training_fee"
    full = make_course(capacity=1)
    client.post(f"/v1/training/{full['slug']}/enrol", headers=m["headers"])
    r = client.post(f"/v1/training/{full['slug']}/enrol", headers=make_member()["headers"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "course_full"
    members_only = make_course(fee_public=None)
    _, _, h = signed_in("member")
    assert client.post(f"/v1/training/{members_only['slug']}/enrol", headers=h).status_code == 403


def test_complete_awards_points_and_one_certificate(client, db, make_course, make_member, signed_in):
    _, _, staff = signed_in("admin")
    m = make_member()
    c = make_course(cpd=7)
    eid = client.post(f"/v1/training/{c['slug']}/enrol", headers=m["headers"]).json()["enrolment_id"]
    r = client.post(f"/v1/admin/enrolments/{eid}/complete", json={}, headers=staff)
    assert r.status_code == 200 and r.json()["certificate_no"].startswith("CERT-")
    again = client.post(f"/v1/admin/enrolments/{eid}/complete", json={}, headers=staff)
    assert again.status_code == 409
    assert db.execute(text("SELECT count(*) FROM dcab.certificates WHERE enrolment_id = :e"), {"e": eid}).scalar_one() == 1
    c2 = make_course(cpd=3)
    e2 = client.post(f"/v1/training/{c2['slug']}/enrol", headers=m["headers"]).json()["enrolment_id"]
    client.post(f"/v1/admin/enrolments/{e2}/complete", json={"cpd_points_awarded": 4}, headers=staff)
    cpd = client.get("/v1/me/cpd", headers=m["headers"]).json()
    assert cpd["total_points"] == 11 and cpd["years"][0]["courses_completed"] == 2
    mine = client.get("/v1/me/training", headers=m["headers"]).json()
    assert {x["status"] for x in mine} == {"completed"}
