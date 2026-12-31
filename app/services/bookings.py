from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Attendee, Block, Booking, BookingSeat, Category, Event, Seat, User , Payment
from app.schemas import AttendeeOut, BookingCreate, BookingOut
from app.services.seats import booking_is_active

HOLD_MINUTES = 10
MAX_OPEN_HOLDS = 3


def show_booking(db: Session, booking: Booking) -> BookingOut:
    block, category, event = db.execute(
        select(Block, Category, Event)
        .join(Category, Block.category_id == Category.id)
        .join(Event, Category.event_id == Event.id)
        .where(Block.id == booking.block_id)
    ).one()
    people = db.execute(
        select(Attendee.name, Seat.row_label, Seat.seat_number)
        .outerjoin(Seat, Attendee.seat_id == Seat.id)
        .where(Attendee.booking_id == booking.id)
        .order_by(Seat.row_label, Seat.seat_number, Attendee.id)
    )
    attendees = [
        AttendeeOut(name=name, seat=f"{row}{number}" if row else None) for name, row, number in people
    ]
    status = booking.status
    if status == "held" and booking.hold_expires_at <= datetime.now(timezone.utc):
        status = "expired"

    payment_status = db.scalar(
        select(Payment.status).where(
            Payment.booking_id == booking.id, Payment.status.in_(["paid", "refunded"])
        )
    )
    
    return BookingOut(
        id=booking.id,
        event_title=event.title,
        starts_at=event.starts_at,
        timezone=event.timezone,
        category=category.name,
        block=block.name,
        seats=[person.seat for person in attendees if person.seat],
        quantity=booking.quantity,
        attendees=attendees,
        attendee_email=booking.attendee_email,
        total_paise=booking.total_paise,
        status=status,
        hold_expires_at=booking.hold_expires_at,
        payment_status=payment_status,
    )


def find_repeated_request(db: Session, user: User, data: BookingCreate) -> Booking | None:
    booking = db.scalar(
        select(Booking).where(Booking.user_id == user.id, Booking.request_key == data.request_key)
    )
    if booking is None:
        return None
    old_people = db.execute(
        select(Attendee.seat_id, Attendee.name).where(Attendee.booking_id == booking.id)
    )
    old_people = sorted((seat_id or 0, name) for seat_id, name in old_people)
    new_people = sorted(zip(data.seat_ids or [0] * len(data.attendee_names), data.attendee_names))
    same = (
        booking.block_id == data.block_id
        and old_people == new_people
        and booking.attendee_email == data.attendee_email
    )
    if not same:
        raise AppError(409, "This request_key was used for a different booking. Use a new one")
    return booking


def lock_block(db: Session, block_id: int) -> Block:
    event = db.scalar(
        select(Event)
        .join(Category, Category.event_id == Event.id)
        .join(Block, Block.category_id == Category.id)
        .where(Block.id == block_id)
        .with_for_update(read=True, of=Event)
    )
    if event is None:
        raise AppError(404, "Block not found")
    if event.status != "scheduled" or event.starts_at <= datetime.now(timezone.utc):
        raise AppError(409, "This event is not open for booking")
    return db.get(Block, block_id, with_for_update=True)


def release_ended_holds(db: Session, block_id: int) -> None:
    ended = list(
        db.scalars(
            update(Booking)
            .where(Booking.block_id == block_id, Booking.status == "held", Booking.hold_expires_at <= func.now())
            .values(status="expired")
            .returning(Booking.id)
        )
    )
    if ended:
        db.execute(
            update(BookingSeat)
            .where(BookingSeat.booking_id.in_(ended), BookingSeat.released_at.is_(None))
            .values(released_at=func.now())
        )


def check_seats(db: Session, block: Block, seat_ids: list[int]) -> None:
    found = db.scalar(select(func.count(Seat.id)).where(Seat.block_id == block.id, Seat.id.in_(seat_ids)))
    if found != len(seat_ids):
        raise AppError(404, "One of these seats is not in this block")
    taken = db.scalars(
        select(Seat)
        .join(BookingSeat, BookingSeat.seat_id == Seat.id)
        .where(Seat.id.in_(seat_ids), BookingSeat.released_at.is_(None))
        .order_by(Seat.row_label, Seat.seat_number)
    ).all()
    if taken:
        names = ", ".join(f"{seat.row_label}{seat.seat_number}" for seat in taken)
        raise AppError(409, f"Already taken: {names}. Please pick another seat")


def check_standing_places(db: Session, block: Block, quantity: int) -> None:
    taken = db.scalar(
        select(func.coalesce(func.sum(Booking.quantity), 0)).where(
            Booking.block_id == block.id, booking_is_active()
        )
    )
    left = block.standing_capacity - taken
    if quantity > left:
        raise AppError(409, f"Only {left} places left in {block.name}")


def hold_booking(db: Session, user: User, data: BookingCreate) -> BookingOut:
    # 1. One request at a time for the same user
    db.execute(select(User.id).where(User.id == user.id).with_for_update(key_share=True))

    # 2. The same request sent twice gives the same booking
    old = find_repeated_request(db, user, data)
    if old:
        return show_booking(db, old)

    open_holds = db.scalar(
        select(func.count(Booking.id)).where(
            Booking.user_id == user.id, Booking.status == "held", Booking.hold_expires_at > func.now()
        )
    )
    if open_holds >= MAX_OPEN_HOLDS:
        raise AppError(409, "You already have 3 unpaid bookings. Pay for one or wait until it ends")

    # 3. Lock the block, so only one person can book in it at a time
    block = lock_block(db, data.block_id)
    release_ended_holds(db, block.id)

    # 4. Check the places
    if block.type == "seated":
        if data.seat_ids is None:
            raise AppError(422, "This block has numbered seats. Send seat_ids")
        check_seats(db, block, data.seat_ids)
        quantity = len(data.seat_ids)
    else:
        if data.quantity is None:
            raise AppError(422, "This is a standing block. Send quantity")
        check_standing_places(db, block, data.quantity)
        quantity = data.quantity

    # 5. Save the booking. The price comes from our database, never from the user
    price = db.scalar(select(Category.price_paise).where(Category.id == block.category_id))
    booking = Booking(
        user_id=user.id,
        block_id=block.id,
        quantity=quantity,
        attendee_email=data.attendee_email,
        total_paise=price * quantity,
        status="held",
        hold_expires_at=datetime.now(timezone.utc) + timedelta(minutes=HOLD_MINUTES),
        request_key=data.request_key,
    )
    db.add(booking)
    try:
        db.flush()
        for seat_id in data.seat_ids or []:
            db.add(BookingSeat(booking_id=booking.id, seat_id=seat_id))

        seat_ids = data.seat_ids or [None] * quantity
        for seat_id, name in zip(seat_ids, data.attendee_names):
            db.add(Attendee(booking_id=booking.id, seat_id=seat_id, name=name))
         
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "This seat was just taken. Please pick another seat")
    return show_booking(db, booking)


def list_my_bookings(db: Session, user: User) -> list[BookingOut]:
    query = select(Booking).where(Booking.user_id == user.id).order_by(Booking.created_at.desc())
    return [show_booking(db, booking) for booking in db.scalars(query).all()]


def get_my_booking(db: Session, user: User, booking_id: UUID) -> BookingOut:
    booking = db.scalar(select(Booking).where(Booking.id == booking_id, Booking.user_id == user.id))
    if booking is None:
        raise AppError(404, "Booking not found")
    return show_booking(db, booking)