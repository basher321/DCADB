"""Certificates (specs/backend/07_events_training.md contract 7 and bulk issue in 6). One valid
certificate per source (partial unique indexes); never deleted; revoked with a reason."""
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from ..core import storage
from ..core.auth import PUBLIC_BASE_URL
from ..core.errors import AppError
from ..core.numbers import dhaka_today, random_code
from . import certificate_pdf
from .audit import write_audit
from .notify import notify

SOURCE_COL = {"membership": "membership_period_id", "training": "enrolment_id", "event_attendance": "registration_id"}


def verify_url(code: str) -> str:
    return f"{PUBLIC_BASE_URL or 'https://dcaban.org'}/certificates/verify/{code}"


def out(c) -> dict:
    return {"id": c["id"], "certificate_no": c["certificate_no"], "kind": c["kind"], "title": c["title"],
            "recipient_name": c["recipient_name"], "issued_on": c["issued_on"], "status": c["status"],
            "verify_url": verify_url(c["verify_code"]), "pdf_url": f"/v1/me/certificates/{c['certificate_no']}.pdf"}


def issue_one(db: Session, *, kind: str, user_id, member_id, source_id, title: str, recipient_name: str):
    """Insert one certificate for a source; returns (row, created). An existing valid one is returned."""
    col = SOURCE_COL[kind]
    existing = db.execute(text(f"SELECT * FROM dcab.certificates WHERE {col} = :s AND status = 'valid'"),
                          {"s": source_id}).mappings().first()
    if existing:
        return existing, False
    try:
        with db.begin_nested():
            cid = db.execute(text(f"""INSERT INTO dcab.certificates (verify_code, kind, user_id, member_id, {col}, title,
                                                                     recipient_name, issued_on)
                                      VALUES (:code, :k, :u, :m, :s, :t, :n, :d) RETURNING id"""),
                             {"code": random_code(16), "k": kind, "u": user_id, "m": member_id, "s": source_id,
                              "t": title[:200], "n": recipient_name[:120], "d": dhaka_today()}).scalar_one()
    except DBAPIError as e:  # a parallel request issued it first (partial unique index)
        if getattr(getattr(e, "orig", None), "sqlstate", None) != "23505":
            raise
        return db.execute(text(f"SELECT * FROM dcab.certificates WHERE {col} = :s AND status = 'valid'"),
                          {"s": source_id}).mappings().one(), False
    return db.execute(text("SELECT * FROM dcab.certificates WHERE id = :c"), {"c": cid}).mappings().one(), True


def issue_for_event(db: Session, *, actor, event_id, ip) -> dict:
    e = db.execute(text("SELECT id, title FROM dcab.events WHERE id = :e FOR UPDATE"), {"e": str(event_id)}).mappings().first()
    if e is None:
        raise AppError("not_found", "No such event.", 404)
    rows = db.execute(text("""SELECT r.id, r.user_id, r.member_id,
                                     COALESCE(m.display_name, u.full_name) AS name,
                                     EXISTS (SELECT 1 FROM dcab.certificates c WHERE c.registration_id = r.id
                                             AND c.status = 'valid') AS has_cert
                              FROM dcab.event_registrations r
                              JOIN dcab.event_attendance a ON a.registration_id = r.id
                              LEFT JOIN dcab.users u ON u.id = r.user_id LEFT JOIN dcab.members m ON m.id = r.member_id
                              WHERE r.event_id = :e"""), {"e": e["id"]}).mappings().all()
    todo = [r for r in rows if r["user_id"] and not r["has_cert"]]
    issued = []
    if todo:
        title = f"Certificate of attendance: {e['title']}"[:200]
        issued = db.execute(text("""
            INSERT INTO dcab.certificates (verify_code, kind, user_id, member_id, registration_id, title,
                                           recipient_name, issued_on)
            SELECT x.code, 'event_attendance', x.uid, x.mid, x.rid, :t, x.name, :d
            FROM unnest(CAST(:codes AS text[]), CAST(:uids AS uuid[]), CAST(:mids AS uuid[]), CAST(:rids AS uuid[]),
                        CAST(:names AS text[])) AS x(code, uid, mid, rid, name)
            ON CONFLICT (registration_id) WHERE status = 'valid' AND registration_id IS NOT NULL DO NOTHING
            RETURNING user_id"""),
            {"t": title, "d": dhaka_today(), "codes": [random_code(16) for _ in todo],
             "uids": [str(r["user_id"]) for r in todo], "mids": [str(r["member_id"]) if r["member_id"] else None
                                                                 for r in todo],
             "rids": [str(r["id"]) for r in todo], "names": [(r["name"] or "Participant")[:120] for r in todo]}
        ).scalars().all()
        for uid in issued:
            notify(db, user_id=uid, kind="certificate", template="certificate_issued",
                   title=f"Your certificate: {e['title']}"[:200],
                   body=f"Your certificate of attendance for {e['title']} is ready in your member portal.")
    counts = {"issued": len(issued), "already_had": sum(1 for r in rows if r["has_cert"]),
              "not_eligible": sum(1 for r in rows if not r["user_id"])}
    write_audit(db, "certificate.issued_batch", f"Attendance certificates for {e['title']}", actor.id, actor.role,
                ip, details=counts, entity_type="event", entity_id=e["id"])
    db.commit()
    return counts


def membership_certificate(db: Session, *, user, ip):
    from .member_service import own_member
    m = own_member(db, user.id)
    today = dhaka_today()
    period = db.execute(text("""SELECT id, period_start FROM dcab.membership_periods
                                WHERE member_id = :m AND status = 'active' AND period_start <= :d
                                  AND (period_end IS NULL OR period_end >= :d)
                                ORDER BY period_start DESC LIMIT 1"""), {"m": m["id"], "d": today}).mappings().first()
    if period is None or m["status"] != "active":
        raise AppError("no_active_membership", "A certificate needs an active membership period.", 409)
    row, created = issue_one(db, kind="membership", user_id=user.id, member_id=m["id"], source_id=period["id"],
                             title=f"Membership certificate {today.year}", recipient_name=m["display_name"])
    if created:
        notify(db, user_id=user.id, kind="certificate", template="certificate_issued",
               title="Your membership certificate", body="Your membership certificate is ready in your member portal.")
        write_audit(db, "certificate.issued", f"Membership certificate {row['certificate_no']}", user.id, user.role, ip,
                    entity_type="certificate", entity_id=row["id"])
        db.commit()
    return row


def mine(db: Session, user_id):
    return db.execute(text("SELECT * FROM dcab.certificates WHERE user_id = :u ORDER BY issued_on DESC, created_at DESC"),
                      {"u": user_id}).mappings().all()


def verify(db: Session, code: str):
    return db.execute(text("""SELECT certificate_no, kind, title, recipient_name, issued_on, status, is_valid
                              FROM dcab.certificate_verification_v WHERE verify_code = :c"""),
                      {"c": code}).mappings().first()


def revoke(db: Session, *, actor, certificate_id, reason: str, ip):
    c = db.execute(text("SELECT * FROM dcab.certificates WHERE id = :c FOR UPDATE"),
                   {"c": str(certificate_id)}).mappings().first()
    if c is None:
        raise AppError("not_found", "No such certificate.", 404)
    if c["status"] != "valid":
        raise AppError("invalid_status", "This certificate is already revoked.", 409)
    db.execute(text("UPDATE dcab.certificates SET status = 'revoked', revoked_at = now(), revoke_reason = :r "
                    "WHERE id = :c"), {"r": reason, "c": c["id"]})
    notify(db, user_id=c["user_id"], kind="certificate", template="certificate.revoked",
           title=f"Certificate {c['certificate_no']} revoked", body=f"Reason: {reason}")
    write_audit(db, "certificate.revoked", f"Certificate {c['certificate_no']} revoked", actor.id, actor.role, ip,
                details={"reason": reason}, entity_type="certificate", entity_id=c["id"])
    db.commit()


def _signature(db: Session) -> dict:
    """BE-12: the signature image and signatory from Settings, when the super admin set them."""
    from ..settings_admin import get_setting
    key = get_setting(db, "brand.signature_key")
    path = storage.path_for(key) if key else None
    if path is None or not path.is_file():
        return {}
    return {"signature_path": path, "signatory_name": get_setting(db, "brand.signatory_name") or "",
            "signatory_title": get_setting(db, "brand.signatory_title") or ""}


def pdf_path(db: Session, *, user, certificate_no: str, staff: bool):
    """Returns (stored path or None, bytes or None, certificate_no). A valid certificate's PDF is made
    on first request and stored once; a revoked one is drawn each time with REVOKED across the page
    (the stored fields can be filled only once, so the stored copy never changes)."""
    c = db.execute(text("SELECT * FROM dcab.certificates WHERE certificate_no = :n"),
                   {"n": certificate_no}).mappings().first()
    if c is None or (str(c["user_id"]) != user.id and not staff):
        raise AppError("not_found", "No such certificate.", 404)
    fields = {"title": c["title"], "recipient_name": c["recipient_name"], "issued_on": f"{c['issued_on']:%d %B %Y}",
              "certificate_no": c["certificate_no"], "verify_url": verify_url(c["verify_code"]),
              **_signature(db)}
    if c["status"] == "revoked":
        return None, certificate_pdf.build({**fields, "revoked": True}), c["certificate_no"]
    key = c["pdf_storage_key"]
    if key is None:
        key = f"private/certificates/{c['issued_on']:%Y}/{c['certificate_no'].lower()}.pdf"
        _, digest = storage.write_new(key, certificate_pdf.build({**fields, "revoked": False}))
        db.execute(text("""UPDATE dcab.certificates SET pdf_storage_key = :k, pdf_sha256 = :h
                           WHERE id = :id AND pdf_storage_key IS NULL"""), {"k": key, "h": digest, "id": c["id"]})
        db.commit()
    return storage.path_for(key), None, c["certificate_no"]
