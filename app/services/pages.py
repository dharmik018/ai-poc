from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, Event, EventImage


def show_rupees(paise: int) -> str:
    """3000000 becomes ₹30,000 and 12550 becomes ₹125.50."""
    rupees, rest = divmod(paise, 100)
    text = str(rupees)
    head, tail = text[:-3], text[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    text = ",".join([*groups, tail])
    return f"₹{text}.{rest:02d}" if rest else f"₹{text}"


def show_date(value: datetime, timezone: str, style: str = "%a, %d %b %Y, %-I:%M %p") -> str:
    """The date and time at the place of the event."""
    return value.astimezone(ZoneInfo(timezone)).strftime(style)


def list_event_cards(db: Session):
    """Upcoming events with their lowest price and first photo."""
    lowest_price = (
        select(func.min(Category.price_paise))
        .where(Category.event_id == Event.id)
        .correlate(Event)
        .scalar_subquery()
    )
    photo = (
        select(EventImage.file_path)
        .where(EventImage.event_id == Event.id, EventImage.kind == "photo")
        .order_by(EventImage.sort_order, EventImage.id)
        .limit(1)
        .correlate(Event)
        .scalar_subquery()
    )
    query = (
        select(Event, lowest_price.label("lowest_price"), photo.label("photo"))
        .where(Event.status == "scheduled", Event.starts_at > func.now())
        .order_by(Event.starts_at)
    )
    return db.execute(query).all()
