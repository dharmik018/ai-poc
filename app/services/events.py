from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Block, Booking, Category, Event, User
from app.schemas import EventCreate, EventUpdate
from app.services.payments import close_bookings


def list_events(db: Session) -> list[Event]:
    query = (
        select(Event)
        .where(Event.status == "scheduled", Event.starts_at > func.now())
        .order_by(Event.starts_at)
    )
    return list(db.scalars(query))


def get_event(db: Session, event_id: int) -> Event | None:
    return db.get(Event, event_id)


def create_event(db: Session, admin: User, data: EventCreate) -> Event:
    event = Event(created_by=admin.id, **data.model_dump())
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def get_event_to_change(db: Session, event_id: int) -> Event:
    event = db.get(Event, event_id, with_for_update=True)
    if event is None:
        raise AppError(404, "Event not found")
    if event.status == "cancelled":
        raise AppError(409, "This event is already cancelled")
    if event.starts_at <= datetime.now(timezone.utc):
        raise AppError(409, "This event has already started")
    return event


def update_event(db: Session, event_id: int, data: EventUpdate) -> Event:
    event = get_event_to_change(db, event_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(event, name, value)
    db.commit()
    db.refresh(event)
    return event


def cancel_event(db: Session, event_id: int) -> Event:
    event = get_event_to_change(db, event_id)
    booking_ids = db.scalars(
        select(Booking.id)
        .join(Block, Booking.block_id == Block.id)
        .join(Category, Block.category_id == Category.id)
        .where(Category.event_id == event_id, Booking.status.in_(["held", "confirmed"]))
    ).all()
    close_bookings(db, booking_ids)
    event.status = "cancelled"
    db.commit()
    db.refresh(event)
    return event