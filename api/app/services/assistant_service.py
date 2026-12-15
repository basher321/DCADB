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
FALLBACK = "Sorry, I have no answer for that. Ask about members, fees, events, leadership or how to apply."
# BE-23: the same fallback in Bangla when the visitor chose Bangla
FALLBACK_BN = "দুঃখিত, এ বিষয়ে আমার কাছে উত্তর নেই। সদস্য, ফি, ইভেন্ট, নেতৃত্ব বা আবেদন করার নিয়ম সম্পর্কে জিজ্ঞেস করুন।"
AI_TOPIC = "AI answer"
NO_EVENTS = "There are no upcoming events right now."
WORD = re.compile(r"[\wঀ-৿]+")  # Bengali vowel signs are combining marks; \w alone would split on them
ANSWER_COLUMNS = "id, topic, keywords, answer, answer_source, display_order AS \"order\", is_active, created_at, updated_at"


def normalise(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").lower()


def words(question: str) -> list[str]:
    return WORD.findall(normalise(question))


def matches(keyword: str, word: str) -> bool:
    """Prefix match; a built-in keyword ending in "$" matches only the whole word ("members$" is not
    "membership"). Staff keywords never contain "$" (schemas.assistant.KEYWORD)."""
    return word == keyword[:-1] if keyword.endswith("$") else word.startswith(keyword)


def score(keywords: list[str], ws: list[str]) -> int:
    return sum(1 for k in keywords if any(matches(k, w) for w in ws))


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


def choose_topic(ws: list[str]) -> tuple[str | None, int]:
    """BE-16 built-in topics (agent_service.TOPICS): the best keyword score; a tie keeps the earlier topic."""
    from .agent_service import TOPICS
    best, best_score = None, 0
    for tid, (_, _, kws) in TOPICS.items():
        s = score(kws, ws)
        if s > best_score:
            best, best_score = tid, s
    return best, best_score


def topic_suggestions(exclude: str | None) -> list[str]:
    from .agent_service import TOPICS
    return [v[0] for k, v in TOPICS.items() if v[0] != exclude][:4]


def _follow_up(db: Session, previous: str | None, question: str, base: str):
    """A question with no topic of its own continues the last answer's topic, when it makes sense there:
    after the member directory, "name" or "show them" lists the members and a word searches for a member."""
    from . import agent_service as agent
    if agent.topic_of_label(previous) != "directory":
        return None
    query = agent.directory_query(question)
    if query:
        out, blocks = agent.directory(db, base, query)
        return None if out.startswith(agent.NO_MATCH) else (out, blocks)
    return agent.directory_list(db, base) if agent.wants_list(words(question)) else None


def ask(db: Session, question: str, base: str = "", previous_topic: str | None = None, lang: str | None = None) -> dict:
    """BE-16: every answer is database data. Staff answers first (their text, with cards for fees and events),
    then the built-in topics; with no keyword match an AI provider picks the topic. BE-23: a question that
    fits no topic ("other") gets an answer an AI provider writes from DCAB's facts only."""
    from . import agent_service as agent
    answers = active_answers(db)
    best, best_score = choose(answers, question)
    tid, t_score = choose_topic(words(question))
    if best is not None and best_score >= t_score:
        log.info("assistant answered", extra={"assistant": best["topic"]})
        out = build_answer(db, best)
        src = agent.STAFF_SOURCE_TOPIC.get(best["answer_source"])
        if src:
            _, blocks = agent.answer(db, src, base)
            blocks = [{"type": "text", "text": out}] + blocks[1:]
        elif any(k in best["keywords"] for k in ("apply", "application", "join", "register")):
            _, blocks = agent.answer(db, "apply", base)  # the staff text, steps, documents per type, apply button
            if not blocks or blocks[0].get("text") != out:
                blocks = [{"type": "text", "text": out}] + blocks
        else:
            blocks = [{"type": "text", "text": out}]
        return {"answer": out, "topic": best["topic"], "suggestions": suggestions(answers, best), "blocks": blocks}
    query = agent.directory_query(question) if tid == "directory" else question if tid == "organizations" else ""
    if tid == "directory" and not query and agent.wants_list(words(question)):
        out, blocks = agent.directory_list(db, base)
        log.info("assistant answered", extra={"assistant": tid})
        return {"answer": out, "topic": agent.label(tid), "suggestions": topic_suggestions(agent.label(tid)),
                "blocks": blocks}
    if tid is None:
        follow = _follow_up(db, previous_topic, question, base)
        if follow:
            log.info("assistant answered", extra={"assistant": "directory"})
            return {"answer": follow[0], "topic": agent.label("directory"),
                    "suggestions": topic_suggestions(agent.label("directory")), "blocks": follow[1]}
    routed = False
    if tid is None:
        route = llm_route(db, question)  # BE-16: only when the super admin turned it on
        if route and route["topic"] != "other":
            tid, query = route["topic"], route["query"] if route["topic"] == "directory" else ""
            routed = True
        elif route:  # BE-23: no topic fits; an AI provider may write the answer from DCAB's facts only
            from . import llm_service
            written = llm_service.answer_from_facts(db, question, agent.facts(db, base), lang)
            if written:
                log.info("assistant answered", extra={"assistant": "ai"})
                return {"answer": written["answer"], "topic": AI_TOPIC, "suggestions": topic_suggestions(None),
                        "blocks": [{"type": "text", "title": "AI", "text": written["answer"]},
                                   {"type": "actions", "actions": [{"label": "Contact page", "kind": "link",
                                                                    "value": "/contact"}]}]}
    if tid is None:
        db.execute(text("INSERT INTO dcab.assistant_unanswered (question) VALUES (:q)"), {"q": question})
        db.commit()
        log.info("assistant answered", extra={"assistant": "fallback"})
        out = FALLBACK_BN if lang == "bn" else FALLBACK
        return {"answer": out, "topic": None, "suggestions": [], "blocks": agent.fallback_blocks(out)}
    out, blocks = agent.answer(db, tid, base, query)
    if routed:  # BE-23: the AI picked the topic, so it also answers the question itself from DCAB's facts
        from . import llm_service
        written = llm_service.answer_from_facts(db, question, f"[{agent.label(tid)}] {out}\n" + agent.facts(db, base),
                                                lang)
        if written:
            log.info("assistant answered", extra={"assistant": f"ai:{tid}"})
            rest = blocks[1:] if blocks and blocks[0].get("type") == "text" else blocks
            return {"answer": written["answer"], "topic": agent.label(tid),
                    "suggestions": topic_suggestions(agent.label(tid)),
                    "blocks": [{"type": "text", "title": "AI", "text": written["answer"]}] + rest}
    log.info("assistant answered", extra={"assistant": tid})
    return {"answer": out, "topic": agent.label(tid), "suggestions": topic_suggestions(agent.label(tid)),
            "blocks": blocks}


def llm_route(db: Session, question: str) -> dict | None:
    """BE-16: the AI providers (failover) only classify the question into a topic; None when off or all fail."""
    from . import agent_service, llm_service
    return llm_service.classify(db, question, agent_service.classifier_topics())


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
