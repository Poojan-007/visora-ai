"""Cache of Gemini image captions, keyed by the SHA-256 of the image bytes.

Captioning the same image twice (e.g. re-running the evaluation) should not
cost a second API call or give a different caption, which keeps experiments
reproducible.
"""
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.db import Base


class CaptionCache(Base):
    __tablename__ = "caption_cache"

    image_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(80))
    caption: Mapped[str] = mapped_column(Text)
