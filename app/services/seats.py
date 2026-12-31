from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Block, Booking, BookingSeat, Category, Event, Seat


def booking_is_active():
    """True for a confirmed booking, or a hold that has not ended."""
    return or_(
        Booking.status == "confirmed",
        and_(Booking.status == "held", Booking.hold_expires_at > func.now()),
    )


def list_blocks(db: Session, event_id: int):
    if db.get(Event, event_id) is None:
        raise AppError(404, "Event not found")

    seat_count = (
        select(func.count(Seat.id)).where(Seat.block_id == Block.id).correlate(Block).scalar_subquery()
    )
    taken = (
        select(func.coalesce(func.sum(Booking.quantity), 0))
        .where(Booking.block_id == Block.id, booking_is_active())
        .correlate(Block)
        .scalar_subquery()
    )
    total = func.coalesce(Block.standing_capacity, seat_count)

    query = (
        select(
            Block.id,
            Category.name.label("category"),
            Block.name,
            Block.type,
            Category.price_paise,
            Block.distance_rank,
            total.label("total_places"),
            (total - taken).label("free_places"),
        )
        .join(Category, Block.category_id == Category.id)
        .where(Category.event_id == event_id)
        .order_by(Block.distance_rank, Block.id)
    )
    return db.execute(query).all()


def list_seats(db: Session, event_id: int, block_id: int):
    block = db.scalar(
        select(Block)
        .join(Category, Block.category_id == Category.id)
        .where(Block.id == block_id, Category.event_id == event_id)
    )
    if block is None:
        raise AppError(404, "Block not found")
    if block.type == "standing":
        raise AppError(409, "This block is standing only, so it has no seat numbers")

    is_taken = exists().where(
        BookingSeat.seat_id == Seat.id,
        BookingSeat.released_at.is_(None),
        BookingSeat.booking_id == Booking.id,
        booking_is_active(),
    )
    query = (
        select(Seat.id, Seat.row_label, Seat.seat_number, (~is_taken).label("is_free"))
        .where(Seat.block_id == block_id)
        .order_by(Seat.row_label, Seat.seat_number)
    )
    return db.execute(query).all()