"""GET /v1/files/application-documents/{doc_id} (specs/backend/04_applications.md): the applicant who
owns the document or an admin; anyone else gets 404. Always a download, never shown inline."""
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import storage
from ..core.auth import CurrentUser, has_permission, require_user
from ..core.errors import AppError
from ..db import get_db

router = APIRouter(prefix="/v1/files", tags=["files"])
EXT = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


@router.get("/application-documents/{doc_id}")
def application_document(doc_id: UUID, user: CurrentUser = Depends(require_user), db: Session = Depends(get_db)):
    row = db.execute(text("""SELECT d.storage_key, d.content_type, d.kind, a.application_no, a.applicant_user_id
                             FROM dcab.application_documents d
                             JOIN dcab.membership_applications a ON a.id = d.application_id
                             WHERE d.id = :d"""), {"d": str(doc_id)}).mappings().first()
    not_found = AppError("not_found", "No such file.", 404)
    if row is None or (str(row["applicant_user_id"]) != user.id and not has_permission(user, "applications")):
        raise not_found
    try:
        path = storage.path_for(row["storage_key"])
    except ValueError:
        raise not_found from None
    if not path.is_file():
        raise not_found
    name = f"{row['application_no']}-{row['kind']}.{EXT.get(row['content_type'], 'bin')}"
    return FileResponse(path, media_type=row["content_type"], filename=name, content_disposition_type="attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
