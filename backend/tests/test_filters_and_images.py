"""Unit tests: filter translation, filter merging, upload validation."""
import io

import pytest
from PIL import Image

from app.models.schemas import Filters
from app.retrieval.vector_store import build_where
from app.utils.images import InvalidImage, load_upload


def test_build_where_empty():
    assert build_where(Filters()) is None


def test_build_where_single_clause_is_unwrapped():
    assert build_where(Filters(category="Jeans")) == {"category": {"$eq": "Jeans"}}


def test_build_where_combines_price_and_attributes():
    where = build_where(Filters(min_price=500, max_price=1000, colour="Black", size="M"))
    assert where == {"$and": [
        {"price": {"$gte": 500.0}}, {"price": {"$lte": 1000.0}},
        {"colour": {"$eq": "Black"}}, {"size_M": {"$eq": True}},
    ]}


def test_explicit_filters_win_over_llm_filters():
    explicit = Filters(max_price=800, colour="")
    llm = Filters(max_price=1000, colour="Black", category="Tshirts")
    merged = explicit.merged_with(llm)
    assert merged.max_price == 800  # user's explicit value wins
    assert merged.colour == "Black"  # empty explicit value is filled from the LLM
    assert merged.category == "Tshirts"


def _png_bytes(fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), "red").save(buf, format=fmt)
    return buf.getvalue()


def test_load_upload_accepts_png_and_jpeg():
    assert load_upload(_png_bytes("PNG"), 8)[1] == "image/png"
    assert load_upload(_png_bytes("JPEG"), 8)[1] == "image/jpeg"


@pytest.mark.parametrize("data", [b"", b"not an image at all"])
def test_load_upload_rejects_garbage(data):
    with pytest.raises(InvalidImage):
        load_upload(data, 8)


def test_load_upload_rejects_other_formats():
    with pytest.raises(InvalidImage, match="JPG"):
        load_upload(_png_bytes("GIF"), 8)


def test_load_upload_rejects_oversized():
    with pytest.raises(InvalidImage, match="larger"):
        load_upload(_png_bytes() + b"\0" * (1024 * 1024 + 10), 1)


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")  # expected: Pillow warns, we reject
def test_load_upload_rejects_decompression_bomb():
    """A ~150 KB PNG that would decode to 49 megapixels must be refused before decoding."""
    buf = io.BytesIO()
    Image.new("RGB", (7000, 7000), "white").save(buf, format="PNG")
    assert len(buf.getvalue()) < 1024 * 1024
    with pytest.raises(InvalidImage, match="too large"):
        load_upload(buf.getvalue(), 8)
