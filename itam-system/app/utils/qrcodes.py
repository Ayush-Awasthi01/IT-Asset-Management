from io import BytesIO

import qrcode
from flask import url_for


def asset_qr_bytes(asset):
    url = url_for("assets.detail", asset_id=asset.id, _external=True)
    image = qrcode.make(url)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
