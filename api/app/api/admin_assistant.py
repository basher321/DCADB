"""Assistant admin (specs/backend/10_reports_assistant.md contract 4): answers, unanswered questions and a
test that stores nothing. Admin and content editors; every change is audited."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, client_ip, require_roles
from ..db import get_db
from ..schemas.assistant import AnswerIn, AnswerOut, AnswerPatch, TryIn, TryOut, UnansweredOut, UnansweredPage
from ..services import assistant_service as svc

router = APIRouter(prefix="/v1/admin/assistant", tags=["admin assistant"])
editors = require_roles("admin", "content_editor")


@router.get("/answers", response_model=list[AnswerOut], dependencies=[Depends(editors)])
def answers(db: Session = Depends(get_db)):
    return svc.list_answers(db)


@router.post("/answers", response_model=AnswerOut, status_code=201)
def create(body: AnswerIn, request: Request, user: CurrentUser = Depends(editors), db: Session = Depends(get_db)):
    return svc.create_answer(db, actor=user, fields=body.model_dump(), ip=client_ip(request))


@router.patch("/answers/{answer_id}", response_model=AnswerOut)
def update(answer_id: UUID, body: AnswerPatch, request: Request, user: CurrentUser = Depends(editors),
           db: Session = Depends(get_db)):
    return svc.update_answer(db, actor=user, answer_id=answer_id, fields=body.model_dump(exclude_unset=True),
                             ip=client_ip(request))


@router.get("/unanswered", response_model=UnansweredPage, dependencies=[Depends(editors)])
def unanswered(reviewed: bool | None = False, page: int = Query(1, ge=1, le=100000),
               limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    items, total = svc.list_unanswered(db, reviewed=reviewed, page=page, limit=limit)
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.post("/unanswered/{question_id}/reviewed", response_model=UnansweredOut)
def reviewed(question_id: UUID, request: Request, user: CurrentUser = Depends(editors),
             db: Session = Depends(get_db)):
    return svc.mark_reviewed(db, actor=user, question_id=question_id, ip=client_ip(request))


@router.post("/test", response_model=TryOut, dependencies=[Depends(editors)])
def try_question(body: TryIn, db: Session = Depends(get_db)):
    return svc.test(db, body.question)
