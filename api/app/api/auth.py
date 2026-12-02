"""Routes /v1/auth/* (specs/backend/02_auth.md; host adaptation of /api/v1/auth).

Thin layer: rate limits, request bodies, cookie handling. The rules live in
app.services.auth_service.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy.orm import Session

from ..core import ratelimit
from ..core.auth import (CurrentUser, clear_session_cookie, client_ip, optional_user, permissions_of, require_user,
                         set_session_cookie)
from ..db import get_db
from ..schemas.auth import (ChangeIn, ForgotIn, LoginIn, MessageOut, RegisterIn, ResetIn, SetupIn, UserResponse,
                            VerifyEmailIn, user_out)
from ..services import auth_service

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def send_queued_background() -> None:
    """After the response: try to send what was queued (BE-03 mailer; the cron job retries)."""
    from ..mailer import send_queued_background as run
    run()


@router.post("/register", status_code=201, response_model=MessageOut)
def register(body: RegisterIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    ratelimit.hit("register", client_ip(request), 5, 600)
    if auth_service.register(db, email=body.email, full_name=body.full_name, password=body.password,
                             phone=body.phone, ip=client_ip(request)):
        background.add_task(send_queued_background)
    return {"message": "Check your email to confirm your account."}


@router.post("/verify-email", response_model=MessageOut)
def verify_email(body: VerifyEmailIn, request: Request, db: Session = Depends(get_db)):
    auth_service.verify_email(db, token=body.token, ip=client_ip(request))
    return {"message": "Your email is confirmed. You can sign in now."}


@router.post("/login", response_model=UserResponse)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    ratelimit.hit("login-ip", ip, 10, 60)
    ratelimit.hit("login-email", body.email, 5, 60)
    user, token = auth_service.login(db, email=body.email, password=body.password, ip=ip,
                                     user_agent=request.headers.get("user-agent"))
    set_session_cookie(response, token)
    return {"user": user_out({**user, "permissions": permissions_of(db, user["id"], user["role"])})}


@router.get("/setup")
def setup_status(db: Session = Depends(get_db)):
    """{"needed": true} while the website has no super admin yet (the staff page then offers setup)."""
    return {"needed": auth_service.setup_needed(db)}


@router.post("/setup", status_code=201, response_model=UserResponse)
def setup(body: SetupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    ratelimit.hit("setup", ip, 5, 600)
    auth_service.setup_first_super_admin(db, email=body.email, password=body.password, ip=ip)
    user, token = auth_service.login(db, email=body.email, password=body.password, ip=ip,
                                     user_agent=request.headers.get("user-agent"))
    set_session_cookie(response, token)
    return {"user": user_out({**user, "permissions": permissions_of(db, user["id"], user["role"])})}


@router.post("/logout", response_model=MessageOut)
def logout(request: Request, response: Response, user: CurrentUser | None = Depends(optional_user),
           db: Session = Depends(get_db)):
    if user is not None:
        auth_service.logout(db, user=user, ip=client_ip(request))
    clear_session_cookie(response)
    return {"message": "Signed out."}


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser = Depends(require_user)):
    return {"user": user_out(user.model_dump())}


@router.get("/session")
def session(user: CurrentUser | None = Depends(optional_user)):
    """Who is signed in, for the website header: {"user": null} (200) when nobody is, so browsers do not
    log an error on every page for signed-out visitors. /v1/auth/me keeps answering 401."""
    return {"user": user_out(user.model_dump()) if user else None}


@router.post("/password/forgot", status_code=202, response_model=MessageOut)
def forgot_password(body: ForgotIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    ratelimit.hit("forgot", client_ip(request), 5, 600)
    if auth_service.forgot_password(db, email=body.email, ip=client_ip(request)):
        background.add_task(send_queued_background)
    return {"message": "If an account uses this email, we have sent a link to reset the password."}


@router.post("/password/reset", response_model=MessageOut)
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    auth_service.reset_password(db, token=body.token, new_password=body.new_password, ip=client_ip(request))
    return {"message": "Your password is changed. Please sign in with the new password."}


@router.post("/password/change", response_model=MessageOut)
def change_password(body: ChangeIn, request: Request, user: CurrentUser = Depends(require_user),
                    db: Session = Depends(get_db)):
    auth_service.change_password(db, user=user, current_password=body.current_password,
                                 new_password=body.new_password, ip=client_ip(request))
    return {"message": "Your password is changed."}
