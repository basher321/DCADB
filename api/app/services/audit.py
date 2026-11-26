"""write_audit (specs/backend/02_auth.md): one audit_logs row, in the caller's transaction."""
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

_DEFAULT = object()


def write_audit(db: Session, action: str, summary: str, user_id=None, role=None, ip=None, details=None,
                entity_type: str | None = "user", entity_id=_DEFAULT) -> None:
    """user_id/role are the actor (None = the system). The entity defaults to the actor's user row."""
    if entity_id is _DEFAULT:
        entity_id = user_id
    if details is None:
        details = "{}"
    elif not isinstance(details, str):
        details = json.dumps(details, default=str)
    db.execute(text("""INSERT INTO dcab.audit_logs (actor_user_id, actor_role, action, entity_type, entity_id,
                                                     summary, details, ip)
                       VALUES (:uid, :role, :action, :etype, :eid, :summary, CAST(:details AS jsonb),
                               CAST(:ip AS inet))"""),
               {"uid": user_id, "role": role, "action": action, "etype": entity_type, "eid": entity_id,
                "summary": summary[:500], "details": details, "ip": ip})
