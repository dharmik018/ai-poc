from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class EventCreate(BaseModel):
    """Data an admin sends to add a new event."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: Annotated[
        str,
        Field(min_length=3, max_length=200, description="Name of the event", examples=["Rock Fest"]),
    ]
    description: Annotated[
        str | None,
        Field(max_length=5000, description="What the event is about", examples=["A night of live rock music."]),
    ] = None
    venue: Annotated[
        str,
        Field(min_length=3, max_length=200, description="Place and city", examples=["Riverfront, Ahmedabad"]),
    ]
    parking_info: Annotated[
        str | None,
        Field(max_length=1000, description="Where visitors can park", examples=["Parking at Gate 2"]),
    ] = None
    starts_at: Annotated[
        AwareDatetime,
        Field(
            description="Start date and time with UTC offset. Must be in the future",
            examples=["2027-02-20T19:00:00+05:30"],
        ),
    ]
    timezone: Annotated[
        str,
        Field(description="Timezone name of the venue", examples=["Asia/Kolkata"]),
    ] = "Asia/Kolkata"

    @field_validator("starts_at")
    @classmethod
    def must_be_in_future(cls, value):
        if value <= datetime.now(timezone.utc):
            raise ValueError("Event date must be in the future")
        return value

    @field_validator("timezone")
    @classmethod
    def must_be_real_timezone(cls, value):
        try:
            ZoneInfo(value)
        except Exception:
            raise ValueError("Unknown timezone. Example: Asia/Kolkata")
        return value


class EventUpdate(EventCreate):
    """Fields an admin wants to change. Fields that are not sent stay the same."""

    title: Annotated[
        str,
        Field(min_length=3, max_length=200, description="New name", examples=["Jazz Night Live"]),
    ] = None
    venue: Annotated[
        str,
        Field(min_length=3, max_length=200, description="New place and city", examples=["Town Hall, Ahmedabad"]),
    ] = None
    starts_at: Annotated[
        AwareDatetime,
        Field(description="New start date and time with UTC offset", examples=["2027-01-23T19:00:00+05:30"]),
    ] = None


class EventOut(BaseModel):
    """Event details that users and Claude can see."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(description="Unique event number")]
    title: Annotated[str, Field(description="Name of the event")]
    description: Annotated[str | None, Field(description="What the event is about")]
    venue: Annotated[str, Field(description="Place and city")]
    parking_info: Annotated[str | None, Field(description="Where visitors can park. Empty if not known")]
    starts_at: Annotated[datetime, Field(description="Start date and time")]
    timezone: Annotated[str, Field(description="Timezone name of the venue")]
    status: Annotated[Literal["scheduled", "cancelled"], Field(description="Whether the event is still on")]


class ImageOut(BaseModel):
    """A picture that belongs to an event."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(description="Unique image number")]
    kind: Annotated[Literal["photo", "seating_chart"], Field(description="Type of picture")]
    file_path: Annotated[str, Field(description="Address of the picture on this server")]
    alt_text: Annotated[str, Field(description="Short text that describes the picture")]


class BlockOut(BaseModel):
    """One area of an event, with its price and free places."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(description="Unique block number")]
    category: Annotated[str, Field(description="Price group, such as Gold or Fan Pit")]
    name: Annotated[str, Field(description="Name of the block")]
    type: Annotated[Literal["seated", "standing"], Field(description="Standing blocks have no seat numbers")]
    price_paise: Annotated[int, Field(description="Price of one ticket in paise. 100 paise = 1 rupee")]
    distance_rank: Annotated[int, Field(description="1 is closest to the stage")]
    total_places: Annotated[int, Field(description="All places in this block")]
    free_places: Annotated[int, Field(description="Places that can be booked now")]


class SeatOut(BaseModel):
    """One seat in a block."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(description="Unique seat number, used when booking")]
    row_label: Annotated[str, Field(description="Row, such as A")]
    seat_number: Annotated[int, Field(description="Number of the seat in its row")]
    is_free: Annotated[bool, Field(description="True if the seat can be booked now")]


class BookingCreate(BaseModel):
    """What a user sends to hold seats or standing places."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    block_id: Annotated[int, Field(description="Block to book in", examples=[2])]
    seat_ids: Annotated[
        list[int] | None,
        Field(min_length=1, max_length=10, description="Seats to book. Only for seated blocks", examples=[[1, 2]]),
    ] = None
    quantity: Annotated[
        int | None,
        Field(ge=1, le=10, description="Number of places. Only for standing blocks", examples=[None]),
    ] = None
    attendee_names: Annotated[
        list[Annotated[str, Field(min_length=2, max_length=100)]],
        Field(
            min_length=1,
            max_length=10,
            description="One name for each place, in the same order as seat_ids",
            examples=[["Ravi", "Rahul"]],
        ),
    ]
    attendee_email: Annotated[
        EmailStr, Field(max_length=255, description="Email to contact about this booking", examples=["ravi@example.com"])
    ]
    request_key: Annotated[
        str,
        Field(min_length=8, max_length=100, description="New text for each new booking", examples=["ravi-jazz-0001"]),
    ]

    @model_validator(mode="after")
    def seats_or_quantity(self):
        if (self.seat_ids is None) == (self.quantity is None):
            raise ValueError("Send seat_ids for a seated block, or quantity for a standing block")
        if self.seat_ids and len(set(self.seat_ids)) != len(self.seat_ids):
            raise ValueError("The same seat is listed twice")
        places = len(self.seat_ids) if self.seat_ids else self.quantity
        if len(self.attendee_names) != places:
            raise ValueError(f"Send {places} attendee names, one for each place")
        return self


class AttendeeOut(BaseModel):
    """One person in a booking."""

    name: Annotated[str, Field(description="Name of the person")]
    seat: Annotated[str | None, Field(description="Their seat, such as A1. Empty for a standing block")]


class BookingOut(BaseModel):
    """A booking, as its owner sees it."""

    id: Annotated[UUID, Field(description="Booking number")]
    event_title: Annotated[str, Field(description="Name of the event")]
    starts_at: Annotated[datetime, Field(description="Start date and time of the event")]
    timezone: Annotated[str, Field(description="Timezone name of the venue")]
    category: Annotated[str, Field(description="Price group, such as Gold")]
    block: Annotated[str, Field(description="Name of the block")]
    seats: Annotated[list[str], Field(description="Seats, such as A1. Empty for a standing block")]
    quantity: Annotated[int, Field(description="Number of places")]
    attendees: Annotated[list[AttendeeOut], Field(description="Everyone who will attend")]
    attendee_email: Annotated[str, Field(description="Email to contact about this booking")]
    total_paise: Annotated[int, Field(description="Total price in paise")]
    status: Annotated[
        Literal["held", "confirmed", "expired", "cancelled"], Field(description="held means not paid yet")
    ]
    hold_expires_at: Annotated[datetime, Field(description="A held booking must be paid before this time")]
    payment_status: Annotated[
        Literal["paid", "refunded"] | None, Field(description="Empty if nothing was paid")
    ]



class BlockCreate(BaseModel):
    """One area to add. Seated blocks need rows, standing blocks need a capacity."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=50, description="Name of the block", examples=["Block X"])]
    type: Annotated[Literal["seated", "standing"], Field(description="Standing blocks have no seat numbers")]
    distance_rank: Annotated[int, Field(ge=1, le=100, description="1 is closest to the stage", examples=[1])]
    rows: Annotated[
        int | None, Field(ge=1, le=26, description="Seated only. 3 makes rows A, B and C", examples=[3])
    ] = None
    seats_per_row: Annotated[
        int | None, Field(ge=1, le=50, description="Seated only. Seats in each row", examples=[10])
    ] = None
    standing_capacity: Annotated[
        int | None, Field(ge=1, le=100000, description="Standing only. Number of places", examples=[None])
    ] = None

    @model_validator(mode="after")
    def right_fields_for_type(self):
        has_seats = self.rows is not None and self.seats_per_row is not None
        has_no_seats = self.rows is None and self.seats_per_row is None
        if self.type == "seated" and not (has_seats and self.standing_capacity is None):
            raise ValueError("A seated block needs rows and seats_per_row, and no standing_capacity")
        if self.type == "standing" and not (has_no_seats and self.standing_capacity is not None):
            raise ValueError("A standing block needs standing_capacity, and no rows or seats_per_row")
        return self


class CategoryCreate(BaseModel):
    """A price group with its blocks."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=2, max_length=50, description="Name of the category", examples=["Bronze"])]
    price_paise: Annotated[
        int, Field(ge=0, le=10_000_000, description="Price of one ticket in paise. 30000 = 300 rupees", examples=[30000])
    ]
    blocks: Annotated[list[BlockCreate], Field(min_length=1, max_length=20, description="Blocks in this category")]


class PriceUpdate(BaseModel):
    """A new price for a category."""

    model_config = ConfigDict(extra="forbid")

    price_paise: Annotated[
        int, Field(ge=0, le=10_000_000, description="New price of one ticket in paise", examples=[35000])
    ]


class CategoryOut(BaseModel):
    """A price group of an event."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(description="Unique category number")]
    name: Annotated[str, Field(description="Name of the category")]
    price_paise: Annotated[int, Field(description="Price of one ticket in paise")]


class UserOut(BaseModel):
    """The logged-in user."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(description="Unique user number")]
    name: Annotated[str, Field(description="Name of the user")]
    email: Annotated[str, Field(description="Email of the user")]
    role: Annotated[Literal["user", "admin"], Field(description="An admin can change events")]