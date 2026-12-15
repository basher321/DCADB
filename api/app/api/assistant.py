"""Public assistant chat (specs/backend/10_reports_assistant.md contract 3; BE-16 agent: database-only answers
with UI blocks, an AI provider may only pick the topic). 20 questions per minute per IP. The question is never
logged. BE-19: a signed-in super admin's message may be a command, carried out by the API itself with their
own session; every change waits for their Confirm. BE-23: AI-written answers from DCAB's facts, the chosen
language, and WhatsApp support numbers for members and staff."""
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Cookie, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import ratelimit
from ..core.auth import CurrentUser, api_base, client_ip, optional_user, require_roles
from ..db import get_db
from ..schemas.assistant import AskIn, AskOut, ConfirmIn, WhatsAppOut
from ..services import assistant_service, chat_service, command_service
from ..settings_admin import get_setting, whatsapp_lines

router = APIRouter(prefix="/v1/assistant", tags=["assistant"])


@router.post("/ask", response_model=AskOut)
def ask(body: AskIn, request: Request, db: Session = Depends(get_db),
        user: CurrentUser | None = Depends(optional_user), dcab_session: str | None = Cookie(None)):
    ratelimit.hit("assistant", client_ip(request), 20, 60)
    if user is not None and user.role == "super_admin":
        ratelimit.hit("assistant-command", user.id, 10, 60)
        out = command_service.command(db, user, dcab_session, body.question)
        if out is not None:
            return out
    return assistant_service.ask(db, body.question, api_base(request), body.previous_topic, body.lang)


@router.get("/whatsapp", response_model=WhatsAppOut)
def whatsapp(lang: Literal["en", "bn"] = Query("en"), db: Session = Depends(get_db),
             user: CurrentUser | None = Depends(optional_user)):
    """BE-23: the WhatsApp support numbers, only for people allowed in Chats (active members and staff);
    everyone else gets an empty list. text is the ready message the link opens WhatsApp with."""
    raw = get_setting(db, "whatsapp.numbers")
    if user is None or not raw or not chat_service.is_full(db, user.id):  # BE-25: guests get no numbers
        return {"numbers": [], "text": ""}
    try:
        lines = whatsapp_lines(raw)
    except ValueError:
        return {"numbers": [], "text": ""}
    me = db.execute(text("""SELECT u.full_name, u.role, m.member_no FROM dcab.users u
                            LEFT JOIN dcab.members m ON m.user_id = u.id AND m.status = 'active'
                            WHERE u.id = :u"""), {"u": str(user.id)}).mappings().one()
    staff = me["role"] in ("content_editor", "finance", "admin", "super_admin")
    if lang == "bn":
        who = "DCAB স্টাফ" if staff and not me["member_no"] else f"সদস্য নং {me['member_no']}"
        msg = f"আসসালামু আলাইকুম DCAB, আমি {me['full_name']} ({who})। আমার যে বিষয়ে সাহায্য দরকার: "
    else:
        who = "DCAB staff" if staff and not me["member_no"] else f"member {me['member_no']}"
        msg = f"Hello DCAB, I am {me['full_name']} ({who}). I need help with: "
    return {"numbers": [{**w, "link": f"https://wa.me/{w['number']}?text={quote(msg)}"} for w in lines],
            "text": msg}


@router.post("/command/confirm", response_model=AskOut)
def confirm(body: ConfirmIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_roles()),
            dcab_session: str | None = Cookie(None)):
    """BE-19: run a change the super admin confirmed in the chat (require_roles() = super admin only)."""
    ratelimit.hit("assistant-confirm", user.id, 20, 60)
    return command_service.confirm(db, user, dcab_session or "", body.token)
