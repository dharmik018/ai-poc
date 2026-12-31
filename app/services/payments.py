from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Block, Booking, BookingSeat, Category, Event, Payment, User
from app.schemas import BookingOut
from app.services.bookings import lock_block, show_booking

REFUND_HOURS = 24


def lock_my_booking(db: Session, user: User, booking_id: UUID) -> Booking:
    block_id = db.scalar(
        select(Booking.block_id).where(Booking.id == booking_id, Booking.user_id == user.id)
    )
    if block_id is None:
        raise AppError(404, "Booking not found")
    lock_block(db, block_id)
    return db.get(Booking, booking_id, with_for_update=True)


def close_bookings(db: Session, booking_ids: list[UUID]) -> None:
    """Cancel bookings, free their seats and refund their payments."""
    db.execute(update(Booking).where(Booking.id.in_(booking_ids)).values(status="cancelled"))
    db.execute(
        update(BookingSeat)
        .where(BookingSeat.booking_id.in_(booking_ids), BookingSeat.released_at.is_(None))
        .values(released_at=func.now())
    )
    db.execute(
        update(Payment)
        .where(Payment.booking_id.in_(booking_ids), Payment.status == "paid")
        .values(status="refunded")
    )


def pay_booking(db: Session, user: User, booking_id: UUID) -> BookingOut:
    booking = lock_my_booking(db, user, booking_id)
    if booking.status == "confirmed":
        return show_booking(db, booking)
    if booking.status == "cancelled":
        raise AppError(409, "This booking is cancelled")
    now = datetime.now(timezone.utc)
    if booking.status == "expired" or booking.hold_expires_at <= now:
        raise AppError(409, "The 10 minutes are over. Please book again")

    db.add(
        Payment(
            booking_id=booking.id,
            amount_paise=booking.total_paise,
            status="paid",
            reference=f"TEST-{uuid4().hex[:12].upper()}",
            paid_at=now,
        )
    )
    booking.status = "confirmed"
    db.commit()
    return show_booking(db, booking)


def cancel_booking(
    db: Session, user: User, booking_id: UUID, only_unpaid: bool = False
) -> BookingOut:
    booking = lock_my_booking(db, user, booking_id)
    if booking.status not in ("held", "confirmed"):
        raise AppError(409, f"This booking is already {booking.status}")
    if only_unpaid and booking.status == "confirmed":
        raise AppError(409, "This booking is paid. Please cancel it on the website")
    if booking.status == "confirmed":
        starts_at = db.scalar(
            select(Event.starts_at)
            .join(Category, Category.event_id == Event.id)
            .join(Block, Block.category_id == Category.id)
            .where(Block.id == booking.block_id)
        )
        if starts_at - datetime.now(timezone.utc) < timedelta(hours=REFUND_HOURS):
            raise AppError(409, "Paid bookings can be cancelled only until 24 hours before the event")
    close_bookings(db, [booking.id])
    db.commit()
    db.refresh(booking)
    return show_booking(db, booking)