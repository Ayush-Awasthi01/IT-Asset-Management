from pathlib import Path
from uuid import uuid4

from flask import current_app
from werkzeug.utils import secure_filename

ALLOWED_UPLOAD_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".pdf",
    ".xlsx",
    ".csv",
    ".txt",
}


def save_upload(file_storage, folder="documents"):
    if not file_storage or not file_storage.filename:
        return None
    original = secure_filename(file_storage.filename)
    suffix = Path(original).suffix.lower()
    from app.models import Document
    from app.extensions import db
    from flask import abort
    content = file_storage.read()
    signatures = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}
    if suffix not in signatures or not content.startswith(signatures[suffix]):
        abort(400, "Choose a PNG or JPEG image.")
    key = f"uploads/{folder}/{uuid4().hex}{suffix}"
    db.session.add(Document(path=key, content=content))
    return key
