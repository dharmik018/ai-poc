from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import User
from workos import WorkOSClient
from app.config import settings

workos = WorkOSClient(api_key=settings.workos_api_key, client_id=settings.workos_client_id)


def find_or_create_user(db: Session, auth_id: str, email: str, email_verified: bool, name: str) -> User:
    """Return our user for this login. A person who logs in for the first time gets a new row."""
    user = db.scalar(select(User).where(User.auth_id == auth_id))
    if user:
        return user
    if not email_verified:
        raise AppError(403, "Please verify your email first")

    user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if user is None:
        user = User(auth_id=auth_id, email=email.lower(), name=name[:100])
        db.add(user)
    elif user.auth_id is None:
        user.auth_id = auth_id
    else:
        raise AppError(409, "This email already belongs to another login")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "Please try to log in again")
    db.refresh(user)
    return user

def find_user_by_login(db: Session, auth_id: str) -> User:
    """Used by Claude's login. A new person gets a row without opening the website first."""
    user = db.scalar(select(User).where(User.auth_id == auth_id))
    if user:
        return user
    try:
        person = workos.user_management.get_user(auth_id)
    except Exception:
        raise AppError(502, "Your login could not be checked. Please try again")
    name = f"{person.first_name or ''} {person.last_name or ''}".strip() or person.email.split("@")[0]
    return find_or_create_user(db, person.id, person.email, person.email_verified, name)