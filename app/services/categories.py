from string import ascii_uppercase

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Block, Booking, Category, Seat
from app.schemas import BlockCreate, CategoryCreate
from app.services.events import get_event_to_change


def get_category(db: Session, event_id: int, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None or category.event_id != event_id:
        raise AppError(404, "Category not found")
    return category


def list_categories(db: Session, event_id: int) -> list[Category]:
    query = select(Category).where(Category.event_id == event_id).order_by(Category.price_paise.desc())
    return list(db.scalars(query))


def save_block(db: Session, category: Category, data: BlockCreate) -> None:
    same_name = db.scalar(
        select(Block.id)
        .join(Category, Block.category_id == Category.id)
        .where(Category.event_id == category.event_id, func.lower(Block.name) == data.name.lower())
    )
    if same_name:
        raise AppError(409, f"This event already has a block named {data.name}")

    block = Block(
        category_id=category.id,
        name=data.name,
        type=data.type,
        standing_capacity=data.standing_capacity,
        distance_rank=data.distance_rank,
    )
    db.add(block)
    db.flush()

    if data.type == "seated":
        for row in ascii_uppercase[: data.rows]:
            for number in range(1, data.seats_per_row + 1):
                db.add(Seat(block_id=block.id, row_label=row, seat_number=number))
        db.flush()


def add_category(db: Session, event_id: int, data: CategoryCreate) -> Category:
    get_event_to_change(db, event_id)
    same_name = db.scalar(
        select(Category.id).where(
            Category.event_id == event_id, func.lower(Category.name) == data.name.lower()
        )
    )
    if same_name:
        raise AppError(409, f"This event already has a category named {data.name}")

    category = Category(event_id=event_id, name=data.name, price_paise=data.price_paise)
    db.add(category)
    db.flush()
    for block in data.blocks:
        save_block(db, category, block)
    db.commit()
    db.refresh(category)
    return category


def change_price(db: Session, event_id: int, category_id: int, price_paise: int) -> Category:
    get_event_to_change(db, event_id)
    category = get_category(db, event_id, category_id)
    category.price_paise = price_paise
    db.commit()
    db.refresh(category)
    return category


def add_block(db: Session, event_id: int, category_id: int, data: BlockCreate) -> Category:
    get_event_to_change(db, event_id)
    category = get_category(db, event_id, category_id)
    save_block(db, category, data)
    db.commit()
    db.refresh(category)
    return category


def delete_block(db: Session, event_id: int, block_id: int) -> None:
    get_event_to_change(db, event_id)
    block = db.get(Block, block_id)
    if block is None or db.get(Category, block.category_id).event_id != event_id:
        raise AppError(404, "Block not found")
    if db.scalar(select(Booking.id).where(Booking.block_id == block_id).limit(1)):
        raise AppError(409, "This block has bookings, so it can't be deleted")
    db.execute(delete(Seat).where(Seat.block_id == block_id))
    db.delete(block)
    db.commit()