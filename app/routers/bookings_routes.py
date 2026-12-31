from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import User
from app.schemas import BookingCreate, BookingOut
from app.services import bookings as booking_service
from app.services import payments as payment_service

router = APIRouter(prefix="/bookings", tags=["Bookings"])


@router.post("", response_model=BookingOut, status_code=201)
def hold_booking(
    data: BookingCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return booking_service.hold_booking(db, user, data)


@router.get("", response_model=list[BookingOut])
def list_my_bookings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return booking_service.list_my_bookings(db, user)


@router.get("/{booking_id}", response_model=BookingOut)
def get_my_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return booking_service.get_my_booking(db, user, booking_id)

@router.post("/{booking_id}/pay", response_model=BookingOut)
def pay_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return payment_service.pay_booking(db, user, booking_id)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return payment_service.cancel_booking(db, user, booking_id)