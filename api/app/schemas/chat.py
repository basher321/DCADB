"""Bodies for chats between people (specs/backend/17_chat.md)."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChatKind = Literal["direct", "group"]
ParticipantRole = Literal["admin", "member"]
MessageKind = Literal["text", "attachment", "system"]
AttachmentKind = Literal["image", "video", "audio", "voice", "document"]
Status = Literal["sent", "delivered", "read"]
# The reactions offered in the chat (one per person per message).
REACTIONS = ("\U0001F44D", "❤️", "\U0001F602", "\U0001F62E", "\U0001F622", "\U0001F64F",
             "\U0001F389", "\U0001F525")
Reaction = Literal[REACTIONS]  # type: ignore[valid-type]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PersonOut(_Out):
    id: UUID
    name: str
    badge: str | None
    subtitle: str | None
    photo_url: str | None
    online: bool
    last_seen_at: datetime | None
    blocked: bool


class PeoplePage(_Out):
    items: list[PersonOut]


class UnreadOut(_Out):
    unread_chats: int
    unread_messages: int


class LastMessage(_Out):
    id: UUID
    sender_name: str
    mine: bool
    kind: MessageKind
    preview: str
    created_at: datetime
    status: Status | None


class ChatSummary(_Out):
    id: UUID
    kind: ChatKind
    title: str
    photo_url: str | None
    other_user_id: UUID | None
    online: bool
    last_seen_at: datetime | None
    typing: list[str]
    last_message: LastMessage | None
    unread: int
    pinned: bool
    archived: bool
    muted: bool
    role: ParticipantRole
    active: bool
    blocked: bool
    created_at: datetime


class ChatList(_Out):
    items: list[ChatSummary]


class ParticipantOut(_Out):
    person: PersonOut
    role: ParticipantRole
    joined_at: datetime


class ChatDetail(_Out):
    chat: ChatSummary
    participants: list[ParticipantOut]


class AttachmentOut(_Out):
    id: UUID
    kind: AttachmentKind
    content_type: str
    file_name: str
    size_bytes: int
    width: int | None
    height: int | None
    url: str


class ReplyOut(_Out):
    id: UUID
    sender_name: str
    kind: MessageKind
    preview: str


class ReactionCount(_Out):
    emoji: str
    count: int
    mine: bool


class MessageOut(_Out):
    id: UUID
    chat_id: UUID
    sender_id: UUID
    sender_name: str
    mine: bool
    kind: MessageKind
    body: str | None
    attachment: AttachmentOut | None
    reply_to: ReplyOut | None
    forwarded: bool
    edited: bool
    deleted: bool
    reactions: list[ReactionCount]
    status: Status | None
    created_at: datetime
    updated_at: datetime


class Receipt(_Out):
    user_id: UUID
    joined_at: datetime
    delivered_at: datetime | None
    last_read_at: datetime | None


class MessagePage(_Out):
    items: list[MessageOut]
    receipts: list[Receipt]
    typing: list[str]
    next_since: datetime
    next_cursor: str | None


class DirectIn(_In):
    user_id: UUID


class GroupIn(_In):
    title: str = Field(min_length=1, max_length=80)
    user_ids: list[UUID] = Field(min_length=1, max_length=255)


class TitleIn(_In):
    title: str = Field(min_length=1, max_length=80)


class UsersIn(_In):
    user_ids: list[UUID] = Field(min_length=1, max_length=255)


class RoleIn(_In):
    role: ParticipantRole


class SettingsIn(_In):
    pinned: bool | None = None
    archived: bool | None = None
    muted: bool | None = None


class SendIn(_In):
    body: str | None = Field(None, max_length=4000)
    attachment_id: UUID | None = None
    reply_to_id: UUID | None = None


class EditIn(_In):
    body: str = Field(min_length=1, max_length=4000)


class ReactionIn(_In):
    emoji: Reaction | None = None  # type: ignore[valid-type]


class ForwardIn(_In):
    chat_ids: list[UUID] = Field(min_length=1, max_length=5)


class BlockIn(_In):
    blocked: bool


class GuestIn(_In):
    """BE-25: start chatting without login: a name and a Bangladesh mobile number."""
    full_name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=11, max_length=20)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("enter your name")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        from ..core.security import normalise_phone
        return normalise_phone(v)


class ChatMeOut(_Out):
    guest: bool
    name: str
