"""BE-17 chats between people in the database (specs/backend/17_chat.md). Everything needs a sign-in;
a chat, message or file the person is not part of is 404. BE-25: POST /guest starts a guest (no login)."""
from datetime import datetime
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session

from ..core import ratelimit, storage
from ..core.auth import CurrentUser, api_base, client_ip, optional_user, require_user, set_session_cookie
from ..core.errors import AppError
from ..db import get_db
from ..schemas.chat import (AttachmentOut, BlockIn, ChatDetail, ChatList, ChatMeOut, ChatSummary, DirectIn, EditIn,
                            ForwardIn, GroupIn, GuestIn, MessageOut, MessagePage, PeoplePage, ReactionIn, RoleIn,
                            SendIn, SettingsIn, TitleIn, UnreadOut, UsersIn)
from ..services import chat_service as svc

router = APIRouter(prefix="/v1/chat", tags=["chat"])


def chat_user(user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)) -> CurrentUser:
    """BE-25: every active account may chat (guests one to one); require_user already checks it is active."""
    if not svc.may_chat(db, user.id):
        raise AppError("chat_members_only", "Chat is for DCAB members and staff. It opens once your membership "
                                            "is approved.", 403)
    return user


@router.post("/guest", response_model=ChatMeOut)
def guest(body: GuestIn, request: Request, response: Response, db: Session = Depends(get_db),
          user: CurrentUser | None = Depends(optional_user)):
    """BE-25: chat without login: a new guest with a normal session cookie. Signed-in people use their account."""
    if user is not None:
        raise AppError("already_signed_in", "You are signed in already. Open Chats to start chatting.", 409)
    ip = client_ip(request)
    ratelimit.hit("chat-guest-ip", ip, 5, 3600)
    out, token = svc.start_guest(db, full_name=body.full_name, phone=body.phone, ip=ip,
                                 user_agent=request.headers.get("user-agent"))
    set_session_cookie(response, token)
    return out


@router.get("/me", response_model=ChatMeOut)
def me(user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.me_out(db, user)


@router.get("/people", response_model=PeoplePage)
def people(request: Request, q: str | None = Query(None, max_length=80), limit: int = Query(30, ge=1, le=50),
           user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return {"items": svc.find_people(db, me=user.id, q=q, limit=limit, base=api_base(request))}


@router.put("/blocks/{user_id}")
def block(user_id: UUID, body: BlockIn, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.set_block(db, me=user.id, user_id=user_id, blocked=body.blocked)


@router.get("/unread", response_model=UnreadOut)
def unread(user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.unread(db, user.id)


@router.get("/chats", response_model=ChatList)
def chats(request: Request, archived: bool = False, q: str | None = Query(None, max_length=80),
          user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return {"items": svc.list_chats(db, me=user.id, archived=archived, q=q, base=api_base(request))}


@router.post("/chats/direct", response_model=ChatSummary)
def direct(body: DirectIn, request: Request, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.open_direct(db, me=user.id, user_id=body.user_id, base=api_base(request))


@router.post("/chats/group", status_code=201, response_model=ChatSummary)
def group(body: GroupIn, request: Request, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.create_group(db, me=user.id, title=body.title, user_ids=body.user_ids, base=api_base(request))


@router.get("/chats/{chat_id}", response_model=ChatDetail)
def chat(chat_id: UUID, request: Request, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.detail(db, me=user.id, chat_id=chat_id, base=api_base(request))


@router.patch("/chats/{chat_id}", response_model=ChatSummary)
def rename(chat_id: UUID, body: TitleIn, request: Request, user: CurrentUser = Depends(chat_user),
           db: Session = Depends(get_db)):
    return svc.rename(db, me=user.id, chat_id=chat_id, title=body.title, base=api_base(request))


@router.post("/chats/{chat_id}/participants", response_model=ChatDetail)
def add(chat_id: UUID, body: UsersIn, request: Request, user: CurrentUser = Depends(chat_user),
        db: Session = Depends(get_db)):
    return svc.add_people(db, me=user.id, chat_id=chat_id, user_ids=body.user_ids, base=api_base(request))


@router.post("/chats/{chat_id}/participants/{user_id}/remove", response_model=ChatDetail)
def remove(chat_id: UUID, user_id: UUID, request: Request, user: CurrentUser = Depends(chat_user),
           db: Session = Depends(get_db)):
    return svc.remove_person(db, me=user.id, chat_id=chat_id, user_id=user_id, base=api_base(request))


@router.post("/chats/{chat_id}/participants/{user_id}/role", response_model=ChatDetail)
def role(chat_id: UUID, user_id: UUID, body: RoleIn, request: Request, user: CurrentUser = Depends(chat_user),
         db: Session = Depends(get_db)):
    return svc.set_role(db, me=user.id, chat_id=chat_id, user_id=user_id, role=body.role, base=api_base(request))


@router.post("/chats/{chat_id}/leave", response_model=ChatSummary)
def leave(chat_id: UUID, request: Request, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.leave(db, me=user.id, chat_id=chat_id, base=api_base(request))


@router.put("/chats/{chat_id}/settings", response_model=ChatSummary)
def settings(chat_id: UUID, body: SettingsIn, request: Request, user: CurrentUser = Depends(chat_user),
             db: Session = Depends(get_db)):
    return svc.settings(db, me=user.id, chat_id=chat_id, pinned=body.pinned, archived=body.archived,
                        muted=body.muted, base=api_base(request))


@router.post("/chats/{chat_id}/delete")
def delete_chat(chat_id: UUID, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    svc.delete_for_me(db, me=user.id, chat_id=chat_id)
    return {"message": "The chat was deleted."}


@router.post("/chats/{chat_id}/read")
def read(chat_id: UUID, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    svc.mark_read(db, me=user.id, chat_id=chat_id)
    return {"status": "read"}


@router.post("/chats/{chat_id}/typing")
def typing(chat_id: UUID, user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    svc.typing(db, me=user.id, chat_id=chat_id)
    return {"status": "typing"}


@router.get("/chats/{chat_id}/messages", response_model=MessagePage)
def messages(chat_id: UUID, request: Request, before: str | None = Query(None, max_length=200),
             since: datetime | None = None, q: str | None = Query(None, max_length=80),
             limit: int = Query(40, ge=1, le=100), user: CurrentUser = Depends(chat_user),
             db: Session = Depends(get_db)):
    return svc.messages(db, me=user.id, chat_id=chat_id, before=before, since=since, q=q, limit=limit,
                        base=api_base(request))


@router.post("/chats/{chat_id}/messages", status_code=201, response_model=MessageOut)
def send(chat_id: UUID, body: SendIn, request: Request, user: CurrentUser = Depends(chat_user),
         db: Session = Depends(get_db)):
    return svc.send(db, me=user.id, chat_id=chat_id, body=body.body, attachment_id=body.attachment_id,
                    reply_to_id=body.reply_to_id, base=api_base(request))


@router.patch("/chats/{chat_id}/messages/{message_id}", response_model=MessageOut)
def edit(chat_id: UUID, message_id: UUID, body: EditIn, request: Request, user: CurrentUser = Depends(chat_user),
         db: Session = Depends(get_db)):
    return svc.edit(db, me=user.id, chat_id=chat_id, message_id=message_id, body=body.body, base=api_base(request))


@router.post("/chats/{chat_id}/messages/{message_id}/delete", response_model=MessageOut)
def delete_message(chat_id: UUID, message_id: UUID, request: Request, user: CurrentUser = Depends(chat_user),
                   db: Session = Depends(get_db)):
    return svc.delete_for_everyone(db, me=user.id, chat_id=chat_id, message_id=message_id, base=api_base(request))


@router.put("/chats/{chat_id}/messages/{message_id}/reaction", response_model=MessageOut)
def reaction(chat_id: UUID, message_id: UUID, body: ReactionIn, request: Request,
             user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.react(db, me=user.id, chat_id=chat_id, message_id=message_id, emoji=body.emoji, base=api_base(request))


@router.post("/chats/{chat_id}/messages/{message_id}/forward", response_model=list[MessageOut])
def forward(chat_id: UUID, message_id: UUID, body: ForwardIn, request: Request,
            user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.forward(db, me=user.id, chat_id=chat_id, message_id=message_id, chat_ids=body.chat_ids,
                       base=api_base(request))


@router.post("/attachments", status_code=201, response_model=AttachmentOut)
def upload(request: Request, file: UploadFile = File(...), voice: bool = Form(False),
           user: CurrentUser = Depends(chat_user), db: Session = Depends(get_db)):
    return svc.upload(db, me=user.id, fileobj=file.file, filename=file.filename, voice=voice, base=api_base(request))


INLINE = ("image/", "audio/", "video/")


@router.get("/files/{attachment_id}")
def file(attachment_id: UUID, request: Request, download: bool = False, user: CurrentUser = Depends(chat_user),
         db: Session = Depends(get_db)):
    row = svc.file_for(db, me=user.id, attachment_id=attachment_id)
    not_found = AppError("not_found", "No such file.", 404)
    try:
        path = storage.path_for(row["storage_key"])
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    inline = not download and row["content_type"].startswith(INLINE)
    name = row["file_name"]
    ascii_name = name.encode("ascii", "replace").decode().replace('"', "").replace("?", "_")
    disposition = f"{'inline' if inline else 'attachment'}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400",
               "Content-Security-Policy": "default-src 'none'; sandbox", "Content-Disposition": disposition,
               "Cross-Origin-Resource-Policy": "same-site"}
    return storage.range_response(path, request.headers.get("range"), row["content_type"], headers)
