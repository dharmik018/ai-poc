from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import get_db
from app.models import User
from app.schemas import ImageOut
from app.services import images as image_service

router = APIRouter(prefix="/events/{event_id}/images", tags=["Images"])


@router.get("", response_model=list[ImageOut])
def list_images(event_id: int, db: Session = Depends(get_db)):
    return image_service.list_images(db, event_id)


@router.post("", response_model=ImageOut, status_code=201)
def add_image(
    event_id: int,
    kind: Annotated[Literal["photo", "seating_chart"], Form(description="Type of picture")],
    alt_text: Annotated[str, Form(min_length=3, max_length=300, description="Short text that describes the picture")],
    file: Annotated[UploadFile, File(description="JPG, PNG or WebP, up to 5 MB")],
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    content = file.file.read(image_service.MAX_BYTES + 1)
    return image_service.add_image(db, event_id, kind, alt_text, content)


@router.delete("/{image_id}", status_code=204)
def delete_image(
    event_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    image_service.delete_image(db, event_id, image_id)