"""Public website content (specs/backend/08_website_content.md contracts 2-7). No login (except
members-only PDFs); rate limited 120/min/IP; JSON answers cached at most 60 seconds."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..core import ratelimit, storage
from ..core.auth import CurrentUser, client_ip, optional_user
from ..db import get_db
from ..schemas.content import (GalleryPublic, PagePublic, PartnerOrgPublic, PartnerPublic, PostKind, PostPublic,
                               PostPublicPage, PublicationPublic, SlidePublic)
from ..services import (gallery_service, media_service, page_service, partner_service, post_service,
                        publication_service, slide_service)

router = APIRouter(prefix="/v1", tags=["public content"])


def public(request: Request, response: Response) -> None:
    """Dependency: rate limit and the 60-second public cache header."""
    ratelimit.hit("content", client_ip(request), 120, 60)
    response.headers["Cache-Control"] = "public, max-age=60"


@router.get("/pages/{slug}", response_model=PagePublic, dependencies=[Depends(public)])
def page(slug: str, db: Session = Depends(get_db)):
    return page_service.public(db, slug)


@router.get("/posts", response_model=PostPublicPage, dependencies=[Depends(public)])
def posts(kind: PostKind | None = None, page: int = Query(1, ge=1, le=10000), limit: int = Query(20, ge=1, le=50),
          db: Session = Depends(get_db)):
    items, total = post_service.public_list(db, kind=kind, page=page, limit=limit)
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.get("/posts/{slug}", response_model=PostPublic, dependencies=[Depends(public)])
def post(slug: str, db: Session = Depends(get_db)):
    return post_service.public_one(db, slug)


@router.get("/latest-updates", response_model=list[PostPublic], dependencies=[Depends(public)])
def latest_updates(db: Session = Depends(get_db)):
    return post_service.latest_updates(db)


@router.get("/announcements", response_model=list[PostPublic], dependencies=[Depends(public)])
def announcements(db: Session = Depends(get_db)):
    return post_service.announcements(db)


@router.get("/hero-slides", response_model=list[SlidePublic], dependencies=[Depends(public)])
def hero_slides(db: Session = Depends(get_db)):
    return slide_service.public(db)


@router.get("/gallery", response_model=list[GalleryPublic], dependencies=[Depends(public)])
def gallery(category: Literal["photos", "videos", "media"] | None = None, db: Session = Depends(get_db)):
    return gallery_service.public(db, category)


@router.get("/partners", response_model=list[PartnerPublic], dependencies=[Depends(public)])
def partners(db: Session = Depends(get_db)):
    return partner_service.public(db)


@router.get("/partner-organizations/{slug}", response_model=PartnerOrgPublic, dependencies=[Depends(public)])
def partner_organization(slug: str, db: Session = Depends(get_db)):
    return partner_service.org_public(db, slug)


@router.get("/publications", response_model=list[PublicationPublic], dependencies=[Depends(public)])
def publications(db: Session = Depends(get_db)):
    return publication_service.public_list(db)


@router.get("/publications/{slug}/pdf")
def publication_pdf(slug: str, request: Request, user: CurrentUser | None = Depends(optional_user),
                    db: Session = Depends(get_db)):
    ratelimit.hit("content", client_ip(request), 120, 60)
    path, access = publication_service.pdf_for(db, slug, user)
    cache = "private, no-store" if access == "members_only" else "public, max-age=86400"
    return FileResponse(path, media_type="application/pdf", filename=f"{slug}.pdf",
                        content_disposition_type="attachment",
                        headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})


@router.get("/media/{media_id}")
def media(media_id: UUID, request: Request, db: Session = Depends(get_db)):
    ratelimit.hit("media", client_ip(request), 600, 60)
    path, mime, kind, sha = media_service.public_file(db, media_id)
    etag = f'"{sha[:32]}"'
    headers = {"Cache-Control": "public, max-age=86400", "ETag": etag, "X-Content-Type-Options": "nosniff",
               "Content-Disposition": "attachment" if kind == "pdf" else "inline"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return storage.range_response(path, request.headers.get("range"), mime, headers)
