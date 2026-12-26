"""Safe handling of user-uploaded images.

Never trust the filename or the declared content type: we check the size,
then let Pillow actually decode the bytes, and reject anything that is not a
real JPEG/PNG or is absurdly large (decompression-bomb protection).
"""
import io

from PIL import Image, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png"}
MAX_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class InvalidImage(ValueError):
    pass


def load_upload(data: bytes, max_mb: int) -> tuple[Image.Image, str]:
    """Validate raw upload bytes; return (RGB PIL image, mime type)."""
    if not data:
        raise InvalidImage("Empty file.")
    if len(data) > max_mb * 1024 * 1024:
        raise InvalidImage(f"Image is larger than {max_mb} MB.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            w, h = probe.size  # read from the header: no pixels decoded yet
            if w * h > MAX_PIXELS:
                # Decompression bomb: a tiny file that decodes to a huge image. Pillow only
                # *warns* below 2x its limit, so we enforce our own hard limit first.
                raise InvalidImage(f"Image is too large ({w}x{h} pixels).")
            probe.verify()  # integrity check without full decode
        img = Image.open(io.BytesIO(data))
        img.load()
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidImage("File is not a valid image.") from exc
    if fmt not in ALLOWED_FORMATS:
        raise InvalidImage("Only JPG, JPEG and PNG images are supported.")
    return img.convert("RGB"), ALLOWED_FORMATS[fmt]
