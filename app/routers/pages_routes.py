from datetime import datetime, timezone
from itertools import groupby
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import User
from app.pages import get_page_user, require_page_user, templates
from app.schemas import BookingCreate
from app.services import bookings as booking_service
from app.services import events as event_service
from app.services import images as image_service
from app.services import pages as page_service
from app.services import payments as payment_service
from app.services import seats as seat_service

router = APIRouter(include_in_schema=False)
MAX_TICKETS = 10


def find_event(db: Session, event_id: int):
    event = event_service.get_event(db, event_id)
    if event is None:
        raise AppError(404, "Event not found")
    return event


def event_is_open(event) -> bool:
    return event.status == "scheduled" and event.starts_at > datetime.now(timezone.utc)


def find_open_block(db: Session, event_id: int, block_id: int):
    """The event and one of its blocks. Stops if the event can't be booked."""
    event = find_event(db, event_id)
    if not event_is_open(event):
        raise AppError(409, "This event is not open for booking")
    for block in seat_service.list_blocks(db, event_id):
        if block.id == block_id:
            return event, block
    raise AppError(404, "Block not found")


# ---------- Pages for everyone ----------


@router.get("/")
def home_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_page_user),
):
    cards = page_service.list_event_cards(db)
    return templates.TemplateResponse(request, "home.html", {"user": user, "cards": cards})


@router.get("/view/{event_id}")
def event_page(
    request: Request,
    event_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_page_user),
):
    event = find_event(db, event_id)
    images = image_service.list_images(db, event_id)
    blocks = seat_service.list_blocks(db, event_id)
    return templates.TemplateResponse(
        request,
        "event.html",
        {
            "user": user,
            "event": event,
            "is_open": event_is_open(event),
            "photos": [image for image in images if image.kind == "photo"],
            "charts": [image for image in images if image.kind == "seating_chart"],
            "rows": [list(row) for _, row in groupby(blocks, key=lambda block: block.distance_rank)],
        },
    )


def show_block(request: Request, db: Session, user, event_id: int, block_id: int, error=None, status_code=200):
    event, block = find_open_block(db, event_id, block_id)
    seats = seat_service.list_seats(db, event_id, block_id) if block.type == "seated" else []
    return templates.TemplateResponse(
        request,
        "block.html",
        {
            "user": user,
            "event": event,
            "block": block,
            "seat_rows": [(row, list(seats)) for row, seats in groupby(seats, key=lambda seat: seat.row_label)],
            "most": min(MAX_TICKETS, block.free_places),
            "error": error,
        },
        status_code=status_code,
    )


@router.get("/view/{event_id}/block/{block_id}")
def block_page(
    request: Request,
    event_id: int,
    block_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_page_user),
):
    return show_block(request, db, user, event_id, block_id)


# ---------- Booking, only after a login ----------


def show_names(request, user, event, block, seats, quantity, names, email, request_key, error=None):
    return templates.TemplateResponse(
        request,
        "names.html",
        {
            "user": user,
            "event": event,
            "block": block,
            "seats": seats,
            "quantity": quantity,
            "names": names,
            "email": email,
            "request_key": request_key,
            "total": block.price_paise * quantity,
            "error": error,
        },
        status_code=422 if error else 200,
    )


def find_chosen_seats(db: Session, event_id: int, block, seat_ids: list[int], quantity: int | None):
    """The chosen seats and the number of tickets."""
    if block.type == "standing":
        if not quantity or not 1 <= quantity <= MAX_TICKETS:
            raise AppError(422, f"Please choose 1 to {MAX_TICKETS} tickets")
        return [], quantity
    seats = [seat for seat in seat_service.list_seats(db, event_id, block.id) if seat.id in seat_ids]
    if not 1 <= len(seats) <= MAX_TICKETS:
        raise AppError(422, f"Please choose 1 to {MAX_TICKETS} seats")
    return seats, len(seats)


@router.get("/view/{event_id}/block/{block_id}/names")
def names_page(
    request: Request,
    event_id: int,
    block_id: int,
    seat_ids: list[int] = Query([]),
    quantity: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_page_user),
):
    event, block = find_open_block(db, event_id, block_id)
    try:
        seats, quantity = find_chosen_seats(db, event_id, block, seat_ids, quantity)
    except AppError as error:
        return show_block(request, db, user, event_id, block_id, error.message, error.status_code)
    return show_names(request, user, event, block, seats, quantity, [], user.email, uuid4().hex)


@router.post("/view/{event_id}/block/{block_id}/book")
def book(
    request: Request,
    event_id: int,
    block_id: int,
    seat_ids: list[int] = Form([]),
    quantity: int | None = Form(None),
    names: list[str] = Form([]),
    email: str = Form(""),
    request_key: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_page_user),
):
    event, block = find_open_block(db, event_id, block_id)
    try:
        seats, quantity = find_chosen_seats(db, event_id, block, seat_ids, quantity)
        data = BookingCreate(
            block_id=block_id,
            seat_ids=[seat.id for seat in seats] or None,
            quantity=None if seats else quantity,
            attendee_names=names,
            attendee_email=email,
            request_key=request_key,
        )
        booking = booking_service.hold_booking(db, user, data)
    except ValidationError:
        message = "Please enter a name with 2 to 100 letters for each ticket, and a correct email"
        return show_names(request, user, event, block, seats, quantity, names, email, uuid4().hex, message)
    except AppError as error:
        db.rollback()
        return show_block(request, db, user, event_id, block_id, error.message, error.status_code)
    return RedirectResponse(f"/my-bookings/{booking.id}", status_code=303)


@router.get("/my-bookings")
def my_bookings_page(
    request: Request, db: Session = Depends(get_db), user: User = Depends(require_page_user)
):
    bookings = booking_service.list_my_bookings(db, user)
    return templates.TemplateResponse(request, "my_bookings.html", {"user": user, "bookings": bookings})


def show_my_booking(request: Request, db: Session, user: User, booking_id: UUID, error=None):
    booking = booking_service.get_my_booking(db, user, booking_id)
    return templates.TemplateResponse(
        request,
        "booking.html",
        {"user": user, "booking": booking, "error": error},
        status_code=409 if error else 200,
    )


@router.get("/my-bookings/{booking_id}")
def booking_page(
    request: Request,
    booking_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_page_user),
):
    return show_my_booking(request, db, user, booking_id)


@router.post("/my-bookings/{booking_id}/pay")
def pay(
    request: Request,
    booking_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_page_user),
):
    try:
        payment_service.pay_booking(db, user, booking_id)
    except AppError as error:
        db.rollback()
        return show_my_booking(request, db, user, booking_id, error.message)
    return RedirectResponse(f"/my-bookings/{booking_id}", status_code=303)


@router.post("/my-bookings/{booking_id}/cancel")
def cancel(
    request: Request,
    booking_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_page_user),
):
    try:
        payment_service.cancel_booking(db, user, booking_id)
    except AppError as error:
        db.rollback()
        return show_my_booking(request, db, user, booking_id, error.message)
    return RedirectResponse(f"/my-bookings/{booking_id}", status_code=303)
