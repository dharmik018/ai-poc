from pathlib import Path

from fastapi import Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError, LoginNeeded
from app.models import User
from app.services.pages import show_date, show_rupees

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

templates = Jinja2Templates(directory=FRONTEND_DIR / "templates")
templates.env.filters["rupees"] = show_rupees
templates.env.filters["event_date"] = show_date


def get_page_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """The logged-in user, or None for a visitor. Pages for everyone use this."""
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None
    return user if user and user.status == "active" else None


def require_page_user(request: Request, user: User | None = Depends(get_page_user)) -> User:
    """The logged-in user. A visitor is sent to the login first."""
    if user:
        return user
    if request.session.get("user_id"):  # logged in, but the account is blocked or deleted
        raise AppError(403, "This account can't be used. Please log out")
    raise LoginNeeded
