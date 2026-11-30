"""Public assistant chat (specs/backend/10_reports_assistant.md contract 3; BE-16 agent: database-only answers
with UI blocks, an AI provider may only pick the topic). 20 questions per minute per IP. The question is never
logged."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..core import ratelimit
from ..core.auth import api_base, client_ip
from ..db import get_db
from ..schemas.assistant import AskIn, AskOut
from ..services import assistant_service

router = APIRouter(prefix="/v1/assistant", tags=["assistant"])


@router.post("/ask", response_model=AskOut)
def ask(body: AskIn, request: Request, db: Session = Depends(get_db)):
    ratelimit.hit("assistant", client_ip(request), 20, 60)
    return assistant_service.ask(db, body.question, api_base(request))
