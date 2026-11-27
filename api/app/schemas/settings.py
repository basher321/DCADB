"""Bodies for site settings (specs/backend/09_notifications_messages.md contract 6)."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SettingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Any


class SettingOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    value: Any


class SettingRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    value: Any
    description: str | None
    is_public: bool
    updated_at: datetime
    updated_by: str | None


class RevisionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Any
    changed_by: str | None
    created_at: datetime
