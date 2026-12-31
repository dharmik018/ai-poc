from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import BlockOut, SeatOut
from app.services import seats as seat_service

router = APIRouter(prefix="/events/{event_id}/blocks", tags=["Seats"])


@router.get("", response_model=list[BlockOut])
def list_blocks(event_id: int, db: Session = Depends(get_db)):
    return seat_service.list_blocks(db, event_id)


@router.get("/{block_id}/seats", response_model=list[SeatOut])
def list_seats(event_id: int, block_id: int, db: Session = Depends(get_db)):
    return seat_service.list_seats(db, event_id, block_id)