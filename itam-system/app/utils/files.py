from io import BytesIO
from pathlib import Path
from uuid import uuid4

from flask import abort
from PIL import Image, ImageOps
from app.models import Document
from app.extensions import db


def save_upload(file_storage, folder="documents"):
    if not file_storage or not file_storage.filename:
        return None
    suffix = Path(file_storage.filename).suffix.lower()
    fmt = {".jpg":"JPEG", ".jpeg":"JPEG", ".png":"PNG"}.get(suffix)
    if not fmt:
        abort(400, "Choose a PNG or JPEG image.")
    source = file_storage.read(5 * 1024 * 1024 + 1)
    if len(source) > 5 * 1024 * 1024:
        abort(413)
    output = BytesIO()
    try:
        with Image.open(BytesIO(source), formats=[fmt]) as image:
            if image.width * image.height > 12000000 or getattr(image, "is_animated", False):
                abort(400, "Use a single image up to 12 megapixels.")
            clean = ImageOps.exif_transpose(image).convert("RGB")
            clean.info.clear()
            clean.save(output, format=fmt, quality=92)
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        abort(400, "Invalid photo.")
    if output.tell() > 8 * 1024 * 1024:
        abort(413)
    key = f"uploads/{folder}/{uuid4().hex}{suffix}"
    db.session.add(Document(path=key, content=output.getvalue()))
    return key
