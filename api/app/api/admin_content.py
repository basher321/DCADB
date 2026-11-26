"""Admin website content: pages, posts, hero slides, gallery, publications, partners and partner
organizations (specs/backend/08_website_content.md contracts 3-7). Content staff only."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, require_roles
from ..db import get_db
from ..schemas.content import (GalleryAdmin, GalleryCreate, GalleryFields, OrderIn, PageAdmin, PageCreate,
                               PageFields, PartnerAdmin, PartnerCreate, PartnerFields, PartnerOrgAdmin,
                               PartnerOrgPatch, PostAdmin, PostCreate, PostFields, PostKind, PostPage,
                               PublicationAdmin, PublicationCreate, PublicationFields, PublishIn, RevisionOut,
                               RevisionRow, SlideAdmin, SlideCreate, SlideFields, Status)
from ..services import (gallery_service, page_service, partner_service, post_service, publication_service,
                        slide_service)

router = APIRouter(prefix="/v1/admin", tags=["admin content"])
staff = require_roles("admin", "content_editor")
Staff = Depends(staff)


def _f(body) -> dict:
    return body.model_dump(exclude_unset=True)


# --- pages ----------------------------------------------------------------------------------------------------------

@router.get("/pages", response_model=list[PageAdmin], dependencies=[Staff])
def pages(db: Session = Depends(get_db)):
    return [dict(r) for r in page_service.admin_list(db)]


@router.post("/pages", status_code=201, response_model=PageAdmin)
def create_page(body: PageCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return page_service.create(db, actor=user, fields=_f(body))


@router.get("/pages/{page_id}", response_model=PageAdmin, dependencies=[Staff])
def get_page(page_id: UUID, db: Session = Depends(get_db)):
    return page_service.get(db, page_id)


@router.patch("/pages/{page_id}", response_model=PageAdmin)
def update_page(page_id: UUID, body: PageFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return page_service.update(db, actor=user, page_id=page_id, fields=_f(body))


@router.post("/pages/{page_id}/publish", response_model=PageAdmin)
def publish_page(page_id: UUID, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return page_service.set_status(db, actor=user, page_id=page_id, status="published")


@router.post("/pages/{page_id}/archive", response_model=PageAdmin)
def archive_page(page_id: UUID, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return page_service.set_status(db, actor=user, page_id=page_id, status="archived")


@router.get("/pages/{page_id}/revisions", response_model=list[RevisionRow], dependencies=[Staff])
def revisions(page_id: UUID, db: Session = Depends(get_db)):
    return [dict(r) for r in page_service.revisions(db, page_id)]


@router.get("/pages/{page_id}/revisions/{revision_no}", response_model=RevisionOut, dependencies=[Staff])
def revision(page_id: UUID, revision_no: int, db: Session = Depends(get_db)):
    return page_service.revision(db, page_id, revision_no)


@router.post("/pages/{page_id}/revisions/{revision_no}/restore", response_model=PageAdmin)
def restore(page_id: UUID, revision_no: int, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return page_service.restore(db, actor=user, page_id=page_id, revision_no=revision_no)


# --- posts ----------------------------------------------------------------------------------------------------------

@router.get("/posts", response_model=PostPage, dependencies=[Staff])
def posts(kind: PostKind | None = None, status: Status | None = None, q: str | None = Query(None, max_length=100),
          page: int = Query(1, ge=1, le=100000), limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    items, total = post_service.admin_list(db, kind=kind, status=status, q=q or None, page=page, limit=limit)
    return {"items": items, "page": page, "limit": limit, "total": total}


@router.post("/posts", status_code=201, response_model=PostAdmin)
def create_post(body: PostCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return post_service.create(db, actor=user, fields=_f(body))


@router.get("/posts/{post_id}", response_model=PostAdmin, dependencies=[Staff])
def get_post(post_id: UUID, db: Session = Depends(get_db)):
    return post_service.get(db, post_id)


@router.patch("/posts/{post_id}", response_model=PostAdmin)
def update_post(post_id: UUID, body: PostFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return post_service.update(db, actor=user, post_id=post_id, fields=_f(body))


@router.post("/posts/{post_id}/publish", response_model=PostAdmin)
def publish_post(post_id: UUID, body: PublishIn, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return post_service.publish(db, actor=user, post_id=post_id, published_at=body.published_at)


def _post_flag(action: Literal["archive", "pin", "unpin"]):
    def handler(post_id: UUID, user: CurrentUser = Staff, db: Session = Depends(get_db)):
        return post_service.set_flag(db, actor=user, post_id=post_id, action=action)
    handler.__name__ = f"{action}_post"
    return handler


for _a in ("archive", "pin", "unpin"):
    router.add_api_route(f"/posts/{{post_id}}/{_a}", _post_flag(_a), methods=["POST"], response_model=PostAdmin)


# --- hero slides ----------------------------------------------------------------------------------------------------

@router.get("/hero-slides", response_model=list[SlideAdmin], dependencies=[Staff])
def slides(db: Session = Depends(get_db)):
    return slide_service.admin_list(db)


@router.post("/hero-slides", status_code=201, response_model=SlideAdmin)
def create_slide(body: SlideCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return slide_service.create(db, actor=user, fields=_f(body))


@router.patch("/hero-slides/order", response_model=list[SlideAdmin])
def order_slides(body: OrderIn, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return slide_service.set_order(db, actor=user, ids=body.ids)


@router.patch("/hero-slides/{slide_id}", response_model=SlideAdmin)
def update_slide(slide_id: UUID, body: SlideFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return slide_service.update(db, actor=user, slide_id=slide_id, fields=_f(body))


# --- gallery --------------------------------------------------------------------------------------------------------

@router.get("/gallery", response_model=list[GalleryAdmin], dependencies=[Staff])
def gallery(category: Literal["photos", "videos", "media"] | None = None, db: Session = Depends(get_db)):
    return gallery_service.admin_list(db, category)


@router.post("/gallery", status_code=201, response_model=GalleryAdmin)
def create_gallery(body: GalleryCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    f = _f(body)
    publish = f.pop("publish", False)
    f.pop("status", None)
    return gallery_service.create(db, actor=user, fields=f, publish=publish)


@router.patch("/gallery/{item_id}", response_model=GalleryAdmin)
def update_gallery(item_id: UUID, body: GalleryFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return gallery_service.update(db, actor=user, item_id=item_id, fields=_f(body))


# --- publications ---------------------------------------------------------------------------------------------------

@router.get("/publications", response_model=list[PublicationAdmin], dependencies=[Staff])
def publications(db: Session = Depends(get_db)):
    return publication_service.admin_list(db)


@router.post("/publications", status_code=201, response_model=PublicationAdmin)
def create_publication(body: PublicationCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return publication_service.create(db, actor=user, fields=_f(body))


@router.patch("/publications/{pub_id}", response_model=PublicationAdmin)
def update_publication(pub_id: UUID, body: PublicationFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return publication_service.update(db, actor=user, pub_id=pub_id, fields=_f(body))


@router.post("/publications/{pub_id}/publish", response_model=PublicationAdmin)
def publish_publication(pub_id: UUID, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return publication_service.set_status(db, actor=user, pub_id=pub_id, status="published")


@router.post("/publications/{pub_id}/archive", response_model=PublicationAdmin)
def archive_publication(pub_id: UUID, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return publication_service.set_status(db, actor=user, pub_id=pub_id, status="archived")


# --- partners and partner organizations -----------------------------------------------------------------------------

@router.get("/partners", response_model=list[PartnerAdmin], dependencies=[Staff])
def partners(db: Session = Depends(get_db)):
    return partner_service.admin_list(db)


@router.post("/partners", status_code=201, response_model=PartnerAdmin)
def create_partner(body: PartnerCreate, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return partner_service.create(db, actor=user, fields=_f(body))


@router.patch("/partners/order", response_model=list[PartnerAdmin])
def order_partners(body: OrderIn, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return partner_service.set_order(db, actor=user, ids=body.ids)


@router.patch("/partners/{partner_id}", response_model=PartnerAdmin)
def update_partner(partner_id: UUID, body: PartnerFields, user: CurrentUser = Staff, db: Session = Depends(get_db)):
    return partner_service.update(db, actor=user, partner_id=partner_id, fields=_f(body))


@router.get("/partner-organizations", response_model=list[PartnerOrgAdmin], dependencies=[Staff])
def partner_organizations(db: Session = Depends(get_db)):
    return partner_service.org_list(db)


@router.patch("/partner-organizations/{org_id}", response_model=PartnerOrgAdmin)
def update_partner_organization(org_id: UUID, body: PartnerOrgPatch, user: CurrentUser = Staff,
                                db: Session = Depends(get_db)):
    return partner_service.org_update(db, actor=user, org_id=org_id, fields=_f(body))
