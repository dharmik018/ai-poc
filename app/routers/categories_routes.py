from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import get_db
from app.schemas import BlockCreate, CategoryCreate, CategoryOut, PriceUpdate
from app.services import categories as category_service

router = APIRouter(prefix="/events/{event_id}", tags=["Categories"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(event_id: int, db: Session = Depends(get_db)):
    return category_service.list_categories(db, event_id)


@router.post(
    "/categories", response_model=CategoryOut, status_code=201, dependencies=[Depends(require_admin)]
)
def add_category(event_id: int, data: CategoryCreate, db: Session = Depends(get_db)):
    return category_service.add_category(db, event_id, data)


@router.patch(
    "/categories/{category_id}", response_model=CategoryOut, dependencies=[Depends(require_admin)]
)
def change_price(event_id: int, category_id: int, data: PriceUpdate, db: Session = Depends(get_db)):
    return category_service.change_price(db, event_id, category_id, data.price_paise)


@router.post(
    "/categories/{category_id}/blocks",
    response_model=CategoryOut,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def add_block(event_id: int, category_id: int, data: BlockCreate, db: Session = Depends(get_db)):
    return category_service.add_block(db, event_id, category_id, data)


@router.delete("/blocks/{block_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_block(event_id: int, block_id: int, db: Session = Depends(get_db)):
    category_service.delete_block(db, event_id, block_id)