import re
from secrets import compare_digest

import jwt
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from workos import WorkOSClient

from app.auth import get_current_user
from app.config import settings
from app.db import get_db
from app.errors import AppError
from app.models import User
from app.schemas import UserOut
from app.services import users as user_service

router = APIRouter(tags=["Login"])
workos = WorkOSClient(api_key=settings.workos_api_key, client_id=settings.workos_client_id)


@router.get("/login")
def login(request: Request, next: str = "/"):
    # Only a page of our own website, never another address
    safe = re.fullmatch(r"/(?![/\\])[\w/?=&%.-]*", next, re.ASCII)
    start = workos.user_management.get_authorization_url_with_pkce(
        provider="authkit", redirect_uri=f"{settings.app_url}/callback"
    )
    request.session["login_state"] = start["state"]
    request.session["login_verifier"] = start["code_verifier"]
    request.session["login_next"] = next if safe else "/"
    return RedirectResponse(start["url"], status_code=303)


@router.get("/callback")
def callback(
    request: Request, code: str | None = None, state: str = "", db: Session = Depends(get_db)
):
    saved_state = request.session.pop("login_state", None)
    verifier = request.session.pop("login_verifier", None)
    next_page = request.session.pop("login_next", "/")
    if not (code and saved_state and verifier and compare_digest(saved_state.encode(), state.encode())):
        raise AppError(400, "Login did not finish. Please open /login again")
    try:
        result = workos.user_management.authenticate_with_code_pkce(code=code, code_verifier=verifier)
    except Exception:
        raise AppError(400, "Login failed. Please open /login again")

    person = result.user
    name = f"{person.first_name or ''} {person.last_name or ''}".strip() or person.email.split("@")[0]
    user = user_service.find_or_create_user(db, person.id, person.email, person.email_verified, name)

    # The token came directly from WorkOS, so we only read its session id here
    token = jwt.decode(result.access_token, options={"verify_signature": False})
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["workos_session_id"] = token["sid"]
    return RedirectResponse(next_page, status_code=303)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout")
def logout(request: Request):
    session_id = request.session.get("workos_session_id")
    request.session.clear()
    if session_id is None:
        return RedirectResponse("/", status_code=303)
    url = workos.user_management.get_logout_url(session_id=session_id)
    return RedirectResponse(url, status_code=303)
