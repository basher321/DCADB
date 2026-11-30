"""Keyword assistant (specs/backend/10_reports_assistant.md contracts 3 and 4; DB-13 tables). No AI model:
the question is lower-cased (Unicode NFC) and split into words, keeping Bangla letters; each active answer
scores the number of its keywords that start some word; the highest score wins, a tie goes to the lower
display_order; zero is the fallback. Fees and events are read live. Nothing about the person who asks is
stored or logged - only the question text of a fallback, and only the topic in the log."""
import logging
import re
import unicodedata

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..core.money import format_taka
from ..core.pagination import offset
from ..core.timeutil import DHAKA
from .audit import write_audit

log = logging.getLogger("dcab.assistant")
FALLBACK = "I can help with fees, renewal, your digital ID, events and applications. Which one do you need?"
NO_EVENTS = "There are no upcoming events right now."
WORD = re.compile(r"[\wঀ-৿]+")  # Bengali vowel signs are combining marks; \w alone would split on them
ANSWER_COLUMNS = "id, topic, keywords, answer, answer_source, display_order AS \"order\", is_active, created_at, updated_at"


def normalise(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").lower()


def words(question: str) -> list[str]:
    return WORD.findall(normalise(question))


def score(keywords: list[str], ws: list[str]) -> int:
    return sum(1 for k in keywords if any(w.startswith(k) for w in ws))


def active_answers(db: Session) -> list[dict]:
    return [dict(r) for r in db.execute(text(f"""SELECT {ANSWER_COLUMNS} FROM dcab.assistant_answers
                                                 WHERE is_active ORDER BY display_order, id""")).mappings()]


def choose(answers: list[dict], question: str) -> tuple[dict | None, int]:
    ws = words(question)
    best, best_score = None, 0
    for a in answers:  # already in display_order: a later answer must score more to win
        s = score(a["keywords"], ws)
        if s > best_score:
            best, best_score = a, s
    return best, best_score


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def fees_text(db: Session) -> str:
    cats = db.execute(text("""SELECT name, CASE WHEN payment_required THEN fee_poisha ELSE 0 END AS fee_poisha,
                                     billing_period FROM dcab.membership_categories
                              WHERE is_active ORDER BY 2, sort_order, code""")).mappings().all()
    if not cats:
        return "Membership fees are not published right now."
    parts = []
    for i, c in enumerate(cats):
        when = "(one time)" if c["billing_period"] == "one_time" else "per year"
        if not c["fee_poisha"]:
            parts.append(f"{c['name']}{' is' if i == 0 else ''} free to register")
            continue
        parts.append(f"{c['name']}{' is' if i == 0 else ''} {format_taka(int(c['fee_poisha']))} {when}")
    return _join(parts) + "."


def events_text(db: Session) -> str:
    rows = db.execute(text("""SELECT title, starts_at, city, mode FROM dcab.event_public_v
                              WHERE status = 'published' AND starts_at > now()
                              ORDER BY starts_at, id LIMIT 3""")).mappings().all()
    if not rows:
        return NO_EVENTS
    parts = []
    for r in rows:
        d = r["starts_at"].astimezone(DHAKA)
        where = f" in {r['city']}" if r["city"] else (" (online)" if r["mode"] == "online" else "")
        parts.append(f"{r['title']} on {d.day} {d:%b}{where}")
    return "; ".join(parts) + "."


def build_answer(db: Session, a: dict) -> str:
    if a["answer_source"] == "membership_fees":
        return fees_text(db)
    if a["answer_source"] == "upcoming_events":
        return events_text(db)
    return a["answer"]


def suggestions(answers: list[dict], chosen: dict | None) -> list[str]:
    return [a["topic"] for a in answers if chosen is None or a["id"] != chosen["id"]][:4]


def ask(db: Session, question: str) -> dict:
    answers = active_answers(db)
    best, _ = choose(answers, question)
    if best is None:
        db.execute(text("INSERT INTO dcab.assistant_unanswered (question) VALUES (:q)"), {"q": question})
        db.commit()
        llm_answer = ask_llm(db, answers, question)  # BE-12: only when the super admin turned it on
        log.info("assistant answered", extra={"assistant": "llm" if llm_answer else "fallback"})
        return {"answer": llm_answer or FALLBACK, "topic": None, "suggestions": suggestions(answers, None)}
    log.info("assistant answered", extra={"assistant": best["topic"]})
    return {"answer": build_answer(db, best), "topic": best["topic"], "suggestions": suggestions(answers, best)}


def facts(db: Session, answers: list[dict]) -> str:
    """DCAB facts for the optional Claude answer: live fees and events, then the staff answers."""
    lines = [f"Membership fees: {fees_text(db)}", f"Upcoming events: {events_text(db)}"]
    lines += [f"{a['topic']}: {a['answer']}" for a in answers if a["answer_source"] == "static" and a["answer"]]
    return "\n".join(lines)


def ask_llm(db: Session, answers: list[dict], question: str) -> str | None:
    from . import llm_service
    cfg = llm_service.config(db)
    if cfg is None:
        return None
    return llm_service.complete(cfg, facts(db, answers), question)


def test(db: Session, question: str) -> dict:
    """Admin check: which answer would be chosen and its score; stores nothing."""
    answers = active_answers(db)
    best, s = choose(answers, question)
    ws = words(question)
    return {"words": ws, "topic": best["topic"] if best else None, "answer_id": best["id"] if best else None,
            "score": s, "answer": build_answer(db, best) if best else FALLBACK,
            "scores": [{"topic": a["topic"], "score": score(a["keywords"], ws)} for a in answers]}


# --- admin -----------------------------------------------------------------------------------------------------------

def list_answers(db: Session) -> list[dict]:
    return [dict(r) for r in db.execute(text(f"""SELECT {ANSWER_COLUMNS} FROM dcab.assistant_answers
                                                 ORDER BY display_order, topic""")).mappings()]


def get_answer(db: Session, answer_id) -> dict:
    row = db.execute(text(f"SELECT {ANSWER_COLUMNS} FROM dcab.assistant_answers WHERE id = :i"),
                     {"i": str(answer_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such answer.", 404)
    return dict(row)


def _check(fields: dict) -> None:
    if fields.get("answer_source", "static") == "static" and not fields.get("answer"):
        raise AppError("validation_error", "A static answer needs its answer text.", 422,
                       {"fields": [{"field": "answer", "message": "required when answer_source is static"}]})


def _save(db: Session, sql: str, params: dict):
    from sqlalchemy.exc import IntegrityError
    try:
        with db.begin_nested():
            return db.execute(text(sql), params).scalar_one()
    except IntegrityError as e:
        if "assistant_answers_topic_key" in str(getattr(e, "orig", e)):
            raise AppError("topic_taken", "Another answer already uses this topic.", 409) from None
        raise


def create_answer(db: Session, *, actor, fields: dict, ip) -> dict:
    _check(fields)
    aid = _save(db, """INSERT INTO dcab.assistant_answers (topic, keywords, answer, answer_source, display_order,
                                                           is_active)
                       VALUES (:topic, CAST(:keywords AS text[]), :answer, :answer_source, :order, :is_active)
                       RETURNING id""", fields)
    write_audit(db, "assistant.answer_changed", f"Assistant answer {fields['topic']} added", actor.id, actor.role, ip,
                details={"change": "created", "topic": fields["topic"]}, entity_type="assistant_answer",
                entity_id=aid)
    db.commit()
    return get_answer(db, aid)


def update_answer(db: Session, *, actor, answer_id, fields: dict, ip) -> dict:
    cur = get_answer(db, answer_id)
    merged = {**cur, **fields}
    _check(merged)
    if fields:
        cols = {"topic": "topic", "keywords": "keywords", "answer": "answer", "answer_source": "answer_source",
                "order": "display_order", "is_active": "is_active"}
        sets = ", ".join(f"{cols[k]} = CAST(:{k} AS text[])" if k == "keywords" else f"{cols[k]} = :{k}"
                         for k in fields)
        _save(db, f"UPDATE dcab.assistant_answers SET {sets} WHERE id = :id RETURNING id", {**fields, "id": cur["id"]})
        write_audit(db, "assistant.answer_changed", f"Assistant answer {merged['topic']} changed", actor.id,
                    actor.role, ip, details={"change": "updated", "fields": sorted(fields), "topic": merged["topic"]},
                    entity_type="assistant_answer", entity_id=cur["id"])
        db.commit()
    return get_answer(db, answer_id)


def list_unanswered(db: Session, *, reviewed: bool | None, page: int, limit: int):
    where = "" if reviewed is None else ("WHERE reviewed_at IS NOT NULL" if reviewed else "WHERE reviewed_at IS NULL")
    total = db.execute(text(f"SELECT count(*) FROM dcab.assistant_unanswered {where}")).scalar_one()
    rows = db.execute(text(f"""SELECT id, question, reviewed_at, created_at FROM dcab.assistant_unanswered {where}
                               ORDER BY created_at DESC, id LIMIT :l OFFSET :o"""),
                      {"l": limit, "o": offset(page, limit)}).mappings().all()
    return [dict(r) for r in rows], total


def mark_reviewed(db: Session, *, actor, question_id, ip) -> dict:
    row = db.execute(text("""UPDATE dcab.assistant_unanswered SET reviewed_at = COALESCE(reviewed_at, now()),
                                    reviewed_by = COALESCE(reviewed_by, :u)
                             WHERE id = :i RETURNING id, question, reviewed_at, created_at"""),
                     {"i": str(question_id), "u": actor.id}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such question.", 404)
    write_audit(db, "assistant.question_reviewed", "Assistant question marked reviewed", actor.id, actor.role, ip,
                entity_type="assistant_unanswered", entity_id=row["id"])
    db.commit()
    return dict(row)
