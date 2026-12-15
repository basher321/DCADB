"""Bodies for the assistant chat and its admin (specs/backend/10_reports_assistant.md contracts 3 and 4).
answer_source is exactly the DB-13 CHECK list. Keywords are single words, stored lower-case in NFC."""
import re
import unicodedata
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

AnswerSource = Literal["static", "membership_fees", "upcoming_events"]
KEYWORD = re.compile(r"^[\wঀ-৿]{2,40}$")


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AskIn(_In):
    question: str = Field(min_length=1, max_length=500)
    previous_topic: str | None = Field(None, max_length=200)  # the topic of the last answer: follow-ups keep it
    lang: Literal["en", "bn"] | None = None  # BE-23: the language the visitor chose in the chat

    @field_validator("question")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("ask a question")
        return v


class Action(_Out):
    """BE-16 generative UI: a button. link -> open href; ask -> send value as a question; apply -> start the
    application in the chat (value: a membership type code or "")."""
    label: str
    kind: Literal["link", "ask", "apply"]
    value: str


class Card(_Out):
    title: str
    subtitle: str | None = None
    body: str | None = None
    image: str | None = None
    href: str | None = None
    badge: str | None = None
    action: Action | None = None


class Block(_Out):
    """BE-19 adds confirm (a super admin's change waiting for Confirm: text "METHOD path", code = JSON body,
    token for /v1/assistant/command/confirm) and data (a result shown as collapsible JSON in code)."""
    type: Literal["text", "cards", "actions", "confirm", "data"]
    title: str | None = None
    text: str | None = None
    items: list[Card] | None = None
    actions: list[Action] | None = None
    code: str | None = None
    token: str | None = None


class WhatsAppNumber(_Out):
    """BE-23: one WhatsApp support number; link opens WhatsApp with the ready message."""
    label: str
    number: str
    link: str


class WhatsAppOut(_Out):
    numbers: list[WhatsAppNumber]
    text: str


class ConfirmIn(_In):
    token: str = Field(min_length=20, max_length=100000)


class AskOut(_Out):
    answer: str
    topic: str | None
    suggestions: list[str]
    blocks: list[Block] = []


def _keywords(v: Any) -> list[str]:
    if not isinstance(v, list) or not 1 <= len(v) <= 30:
        raise ValueError("enter 1 to 30 keywords")
    out = []
    for k in v:
        if not isinstance(k, str):
            raise ValueError("keywords are text")
        k = unicodedata.normalize("NFC", k.strip()).lower()
        if not KEYWORD.fullmatch(k) or "_" in k:
            raise ValueError("each keyword is one word of 2 to 40 letters or digits")
        if k not in out:
            out.append(k)
    return out


class AnswerIn(_In):
    topic: str = Field(min_length=2, max_length=60)
    keywords: list[str]
    answer: str | None = Field(None, min_length=1, max_length=2000)
    answer_source: AnswerSource = "static"
    order: int = Field(0, ge=0, le=10000)
    is_active: bool = True

    @field_validator("keywords")
    @classmethod
    def _kw(cls, v):
        return _keywords(v)

    @field_validator("topic")
    @classmethod
    def _topic(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("enter a topic of 2 to 60 characters")
        return v


class AnswerPatch(_In):
    topic: str | None = Field(None, min_length=2, max_length=60)
    keywords: list[str] | None = None
    answer: str | None = Field(None, min_length=1, max_length=2000)
    answer_source: AnswerSource | None = None
    order: int | None = Field(None, ge=0, le=10000)
    is_active: bool | None = None

    @field_validator("topic", "keywords", "answer_source", "order", "is_active")
    @classmethod
    def _no_null(cls, v, info):
        if v is None:
            raise ValueError("leave the field out instead of sending null")
        return _keywords(v) if info.field_name == "keywords" else v


class AnswerOut(_Out):
    id: UUID
    topic: str
    keywords: list[str]
    answer: str | None
    answer_source: AnswerSource
    order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UnansweredOut(_Out):
    id: UUID
    question: str
    reviewed_at: datetime | None
    created_at: datetime


class UnansweredPage(_Out):
    items: list[UnansweredOut]
    page: int
    limit: int
    total: int


class TryIn(_In):
    question: str = Field(min_length=1, max_length=500)


class TopicScore(_Out):
    topic: str
    score: int


class TryOut(_Out):
    words: list[str]
    topic: str | None
    answer_id: UUID | None
    score: int
    answer: str
    scores: list[TopicScore]
