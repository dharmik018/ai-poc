from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import EventImage
from app.services.events import get_event_to_change

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000


def make_clean_image(content: bytes) -> Image.Image:
    if len(content) > MAX_BYTES:
        raise AppError(413, "Image must be 5 MB or smaller")
    try:
        image = Image.open(BytesIO(content), formats=["JPEG", "PNG", "WEBP"])
        too_big = image.width * image.height > MAX_PIXELS
        if not too_big:
            image = ImageOps.exif_transpose(image).convert("RGB")
    except Exception:
        raise AppError(415, "Please upload a valid JPG, PNG or WebP image")
    if too_big:
        raise AppError(413, "Image is too large. Use one under 25 megapixels")
    image.thumbnail((2000, 2000))
    return image


def add_image(db: Session, event_id: int, kind: str, alt_text: str, content: bytes) -> EventImage:
    get_event_to_change(db, event_id)
    image = make_clean_image(content)

    file_name = f"{uuid4().hex}.webp"
    path = UPLOAD_DIR / file_name
    image.save(path, "WEBP", quality=85, exif=b"")

    row = EventImage(event_id=event_id, kind=kind, alt_text=alt_text, file_path=f"/uploads/{file_name}")
    db.add(row)
    try:
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    db.refresh(row)
    return row


def list_images(db: Session, event_id: int) -> list[EventImage]:
    query = (
        select(EventImage)
        .where(EventImage.event_id == event_id)
        .order_by(EventImage.sort_order, EventImage.id)
    )
    return list(db.scalars(query))


def delete_image(db: Session, event_id: int, image_id: int) -> None:
    row = db.get(EventImage, image_id)
    if row is None or row.event_id != event_id:
        raise AppError(404, "Image not found")
    path = UPLOAD_DIR / Path(row.file_path).name
    db.delete(row)
    db.commit()
    path.unlink(missing_ok=True)