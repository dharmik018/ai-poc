from urllib.parse import quote

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.db import get_db
from app.errors import AppError, LoginNeeded
from app.pages import FRONTEND_DIR, templates
from app.routers import (
    auth_routes,
    bookings_routes,
    categories_routes,
    events_routes,
    images_routes,
    pages_routes,
    seats_routes,
)
from app.services.images import UPLOAD_DIR

app = FastAPI(title="Event Booking POC")
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    max_age=8 * 60 * 60,
    same_site="lax",
    https_only=settings.app_url.startswith("https"),
)
app.include_router(auth_routes.router)
app.include_router(events_routes.router)
app.include_router(images_routes.router)
app.include_router(seats_routes.router)
app.include_router(bookings_routes.router)
app.include_router(categories_routes.router)
app.include_router(pages_routes.router)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.exception_handler(AppError)
def show_app_error(request: Request, error: AppError):
    if "text/html" in request.headers.get("accept", ""):  # a person in a browser
        return templates.TemplateResponse(
            request, "error.html", {"message": error.message}, status_code=error.status_code
        )
    return JSONResponse(status_code=error.status_code, content={"detail": error.message})


@app.exception_handler(LoginNeeded)
def ask_for_login(request: Request, error: LoginNeeded):
    page = "/"
    if request.method == "GET":
        page = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/login?next={quote(page, safe='')}", status_code=303)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    name = db.execute(text("SELECT current_database()")).scalar_one()
    return {"database": name}
