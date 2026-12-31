from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Block, Category, Event, Seat, User


def add_seats(db, block, rows, seats_per_row):
    for row in rows:
        for number in range(1, seats_per_row + 1):
            db.add(Seat(block_id=block.id, row_label=row, seat_number=number))


def main():
    with SessionLocal() as db:
        if db.scalar(select(User).limit(1)):
            print("Data already exists. Nothing was added.")
            return

        asha = User(name="Asha", email="asha@example.com", role="admin")
        ravi = User(name="Ravi", email="ravi@example.com")
        meera = User(name="Meera", email="meera@example.com")
        db.add_all([asha, ravi, meera])
        db.flush()

        jazz = Event(
            created_by=asha.id,
            title="Jazz Night",
            description="An evening of live jazz.",
            venue="City Hall, Ahmedabad",
            parking_info="Parking at Gate 2",
            starts_at=datetime(2027, 1, 16, 19, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
        )
        db.add(jazz)
        db.flush()

        gold = Category(event_id=jazz.id, name="Gold", price_paise=100000)
        silver = Category(event_id=jazz.id, name="Silver", price_paise=50000)
        fan_pit = Category(event_id=jazz.id, name="Fan Pit", price_paise=150000)
        db.add_all([gold, silver, fan_pit])
        db.flush()

        pit = Block(category_id=fan_pit.id, name="Pit", type="standing", standing_capacity=200, distance_rank=1)
        block_a = Block(category_id=gold.id, name="Block A", type="seated", distance_rank=2)
        block_b = Block(category_id=silver.id, name="Block B", type="seated", distance_rank=3)
        db.add_all([pit, block_a, block_b])
        db.flush()

        add_seats(db, block_a, rows="ABCDE", seats_per_row=10)
        add_seats(db, block_b, rows="ABCDEFGHIJ", seats_per_row=10)

        db.commit()
        print("Sample data added.")


if __name__ == "__main__":
    main()