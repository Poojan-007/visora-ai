"""Shared API helpers: form-encoded filters and image upload parsing."""
from fastapi import Form, HTTPException, UploadFile

from app.config import get_settings
from app.models.schemas import Filters
from app.utils.images import InvalidImage, load_upload


def _opt_float(v: str | None) -> float | None:
    if v is None or v.strip() == "":
        return None
    try:
        f = float(v)
    except ValueError as exc:
        raise HTTPException(422, f"Invalid number: {v!r}") from exc
    if f < 0:
        raise HTTPException(422, "Prices cannot be negative.")
    return f


def _opt_str(v: str | None) -> str | None:
    return v.strip() if v and v.strip() else None


def filters_form(
    min_price: str | None = Form(None), max_price: str | None = Form(None),
    category: str | None = Form(None), brand: str | None = Form(None), gender: str | None = Form(None),
    colour: str | None = Form(None), size: str | None = Form(None), material: str | None = Form(None),
) -> Filters:
    """Filters sent as multipart form fields (used by the image upload endpoints)."""
    return Filters(
        min_price=_opt_float(min_price), max_price=_opt_float(max_price), category=_opt_str(category),
        brand=_opt_str(brand), gender=_opt_str(gender), colour=_opt_str(colour), size=_opt_str(size),
        material=_opt_str(material),
    )


async def read_image(file: UploadFile):
    data = await file.read()
    try:
        img, mime = load_upload(data, get_settings().max_upload_mb)
    except InvalidImage as exc:
        raise HTTPException(415 if "supported" in str(exc) else 400, str(exc)) from exc
    return img, data, mime
