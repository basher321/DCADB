"""Public assistant chat (specs/backend/10_reports_assistant.md contract 3; BE-16 agent: database-only answers
with UI blocks, an AI provider may only pick the topic). 20 questions per minute per IP. The question is never
logged. BE-19: a signed-in super admin's message may be a command, carried out by the API itself with their
own session; every change waits for their Confirm."""
from fastapi import APIRouter, Cookie, Depends, Request
from sqlalchemy.orm import Session

from ..core import ratelimit
from ..core.auth import CurrentUser, api_base, client_ip, optional_user, require_roles
from ..db import get_db
from ..schemas.assistant import AskIn, AskOut, ConfirmIn
from ..services import assistant_service, command_service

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
    return assistant_service.ask(db, body.question, api_base(request), body.previous_topic)


@router.post("/command/confirm", response_model=AskOut)
def confirm(body: ConfirmIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_roles()),
            dcab_session: str | None = Cookie(None)):
    """BE-19: run a change the super admin confirmed in the chat (require_roles() = super admin only)."""
    ratelimit.hit("assistant-confirm", user.id, 20, 60)
    return command_service.confirm(db, user, dcab_session or "", body.token)
