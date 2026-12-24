import json

from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models import AuditLog


def _json(value):
    if value is None:
        return None
    return json.dumps(value, default=str, sort_keys=True)


def log_action(action, entity_type, entity_id, old_value=None, new_value=None, user=None):
    actor = user
    if actor is None and has_request_context() and current_user.is_authenticated:
        actor = current_user
    ip_address = request.remote_addr if has_request_context() else None
    entry = AuditLog(
        user_id=actor.id if actor else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        old_value=_json(old_value),
        new_value=_json(new_value),
        ip_address=ip_address,
    )
    db.session.add(entry)
    from app.operations.assurance import seal
    seal(entry)
    return entry


def snapshot(obj, fields):
    return {field: getattr(obj, field) for field in fields}
