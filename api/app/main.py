"""DCAB API (FastAPI). Served on api.dcaban.org via Passenger (WSGI bridge in passenger_wsgi.py)."""
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .api.admin_applications import router as admin_applications_router
from .api.admin_assistant import router as admin_assistant_router
from .api.admin_audit import router as admin_audit_router
from .api.admin_backup import router as admin_backup_router
from .api.admin_dashboard import router as admin_dashboard_router
from .api.admin_reports import router as admin_reports_router
from .api.assistant import router as assistant_router
from .api.admin_categories import router as admin_categories_router
from .api.admin_committees import router as admin_committees_router
from .api.admin_content import router as admin_content_router
from .api.admin_finance import router as admin_finance_router
from .api.admin_events import router as admin_events_router
from .api.admin_media import router as admin_media_router
from .api.admin_messages import router as admin_messages_router
from .api.admin_members import router as admin_members_router
from .api.admin_settings import router as admin_settings_router
from .api.admin_training import router as admin_training_router
from .api.certificates import router as certificates_router
from .api.chat import router as chat_router
from .api.contact import router as contact_router
from .api.admin_users import router as admin_users_router
from .api.applications import router as applications_router
from .api.auth import router as auth_router
from .api.files import router as files_router
from .api.member_events import router as member_events_router
from .api.me_notifications import router as me_notifications_router
from .api.member_finance import router as member_finance_router
from .api.member_portal import router as member_portal_router
from .api.payments import router as payments_router
from .api.sslcommerz_callbacks import router as sslcommerz_router
from .api.membership_public import router as membership_public_router
from .api.public_committees import router as public_committees_router
from .api.public_content import router as public_content_router
from .api.public_events import router as public_events_router
from .api.public_settings import router as public_settings_router
from .api.public_members import router as public_members_router
from .core import errors, storage
from .core import config as gateway_config
from .core.auth import origin_allowed, origin_exempt
from .core import logging as dcab_logging
from .core.request_id import RequestContextMiddleware
from .health import router as health_router
from .public import router as public_router
from .settings_admin import router as settings_router

ALLOWED_ORIGINS = [o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o]

dcab_logging.setup(os.environ.get("LOG_LEVEL", "INFO"))
gateway_config.check_startup()  # staging can never be switched to the live SSLCommerz gateway
gateway_config.check_messaging()  # BE-09: live mail/SMS only in production; redirect needs its inbox
if os.environ.get("PG_DB"):
    storage.configure(os.environ.get("STORAGE_ROOT"))  # start-up refuses an unusable STORAGE_ROOT

app = FastAPI(
    title="DCAB API",
    version="0.5.0",
    docs_url="/docs" if os.environ.get("API_DOCS", "1") == "1" else None,
    # QA audit: with API_DOCS=0 (production) the endpoint list is not published either
    openapi_url="/openapi.json" if os.environ.get("API_DOCS", "1") == "1" else None,
    redoc_url=None,
)
errors.install(app)


@app.middleware("http")
async def reject_foreign_origins(request: Request, call_next):
    """Cross-site request forgery guard: a browser sends Origin on every POST/PUT/PATCH/DELETE.
    If it is present it must be one of our own sites (CORS_ORIGINS or PUBLIC_BASE_URL), else
    403 bad_origin. (Requests without Origin, such as server to server calls, carry no browser
    cookies of a victim and pass.)"""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and not origin_allowed(origin) and not origin_exempt(request.url.path):
            return errors.error_response(403, "bad_origin", "This request came from an unknown site.")
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
# Outermost: every response, including errors and the safe 500, carries X-Request-ID.
app.add_middleware(RequestContextMiddleware)

app.include_router(health_router)
app.include_router(public_router)
app.include_router(auth_router)
app.include_router(settings_router)
app.include_router(admin_users_router)
app.include_router(admin_audit_router)
app.include_router(membership_public_router)
app.include_router(applications_router)
app.include_router(admin_applications_router)
app.include_router(files_router)
app.include_router(public_members_router)
app.include_router(member_portal_router)
app.include_router(admin_members_router)
app.include_router(payments_router)
app.include_router(sslcommerz_router)
app.include_router(member_finance_router)
app.include_router(admin_finance_router)
app.include_router(public_events_router)
app.include_router(member_events_router)
app.include_router(admin_events_router)
app.include_router(admin_training_router)
app.include_router(certificates_router)
app.include_router(public_content_router)
app.include_router(public_committees_router)
app.include_router(admin_media_router)
app.include_router(admin_content_router)
app.include_router(admin_committees_router)
app.include_router(admin_categories_router)
app.include_router(me_notifications_router)
app.include_router(contact_router)
app.include_router(admin_messages_router)
app.include_router(admin_settings_router)
app.include_router(public_settings_router)
app.include_router(admin_dashboard_router)
app.include_router(admin_reports_router)
app.include_router(assistant_router)
app.include_router(admin_assistant_router)
app.include_router(chat_router)
app.include_router(admin_backup_router)
