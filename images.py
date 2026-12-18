"""Avatar processing: accept only real images, re-encode to a small PNG."""
from PIL import Image

ALLOWED_FORMATS = {"PNG", "JPEG", "GIF", "WEBP"}
MAX_PIXELS = 25_000_000          # decompression-bomb guard
AVATAR_SIZE = 256
MAX_BYTES = 300 * 1024

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def process_avatar(stream):
    """Return PNG bytes (<= 300 KB, max 256px) or None if the file isn't a valid image.

    Re-encoding strips metadata and any hidden non-image payload.
    """
    import io
    try:
        probe = Image.open(stream)
        probe.verify()
        stream.seek(0)
        img = Image.open(stream)
        if img.format not in ALLOWED_FORMATS:
            return None
        img.load()
        img = img.convert("RGBA")
        for size in (AVATAR_SIZE, 192, 128):
            work = img.copy()
            work.thumbnail((size, size))
            out = io.BytesIO()
            work.save(out, "PNG", optimize=True)
            if out.tell() <= MAX_BYTES:
                return out.getvalue()
    except Exception:
        return None
    return None
