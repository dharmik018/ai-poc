import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active', 'blocked')", name="ck_users_status"),
        UniqueConstraint("auth_id", name="uq_users_auth_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    auth_id: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), server_default="user")
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("status IN ('scheduled', 'cancelled')", name="ck_events_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    venue: Mapped[str] = mapped_column(String(200))
    parking_info: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timezone: Mapped[str] = mapped_column(String(50), server_default="Asia/Kolkata")
    status: Mapped[str] = mapped_column(String(20), server_default="scheduled")


class EventImage(Base):
    __tablename__ = "event_images"
    __table_args__ = (
        CheckConstraint("kind IN ('photo', 'seating_chart')", name="ck_event_images_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    file_path: Mapped[str] = mapped_column(String(500))
    alt_text: Mapped[str] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(server_default="0")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("event_id", "name", name="uq_categories_event_name"),
        CheckConstraint("price_paise >= 0", name="ck_categories_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    name: Mapped[str] = mapped_column(String(50))
    price_paise: Mapped[int]


class Block(Base):
    __tablename__ = "blocks"
    __table_args__ = (
        UniqueConstraint("category_id", "name", name="uq_blocks_category_name"),
        CheckConstraint(
            "(type = 'seated' AND standing_capacity IS NULL)"
            " OR (type = 'standing' AND standing_capacity IS NOT NULL AND standing_capacity > 0)",
            name="ck_blocks_type_capacity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(50))
    type: Mapped[str] = mapped_column(String(20))
    standing_capacity: Mapped[int | None]
    distance_rank: Mapped[int] = mapped_column(server_default="1")


class Seat(Base):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("block_id", "row_label", "seat_number", name="uq_seats_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"))
    row_label: Mapped[str] = mapped_column(String(5))
    seat_number: Mapped[int]


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_bookings_user_request"),
        CheckConstraint("quantity BETWEEN 1 AND 10", name="ck_bookings_quantity"),
        CheckConstraint("total_paise >= 0", name="ck_bookings_total"),
        CheckConstraint(
            "status IN ('held', 'confirmed', 'expired', 'cancelled')", name="ck_bookings_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"), index=True)
    quantity: Mapped[int]
    attendee_email: Mapped[str] = mapped_column(String(255))
    total_paise: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), server_default="held")
    hold_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_key: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class Attendee(Base):
    __tablename__ = "attendees"
    __table_args__ = (
        UniqueConstraint("booking_id", "seat_id", name="uq_attendees_booking_seat"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    seat_id: Mapped[int | None] = mapped_column(ForeignKey("seats.id"))
    name: Mapped[str] = mapped_column(String(100))


class BookingSeat(Base):
    __tablename__ = "booking_seats"
    __table_args__ = (
        Index(
            "uq_booking_seats_active",
            "seat_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    seat_id: Mapped[int] = mapped_column(ForeignKey("seats.id"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="ck_payments_amount"),
        CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'refunded')", name="ck_payments_status"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    amount_paise: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    reference: Mapped[str] = mapped_column(String(100), unique=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))