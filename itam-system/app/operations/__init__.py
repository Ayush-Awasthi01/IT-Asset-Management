from flask import Blueprint, abort, redirect, request, flash, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError
from datetime import date
from decimal import Decimal, InvalidOperation

from app.extensions import db
from app.services.audit import log_action

bp = Blueprint("ops", __name__, url_prefix="/ops")


def field(key, size=150, required=True):
    value = request.form.get(key,"").strip()
    if chr(0) in value or len(value)>size or (required and not value):
        abort(400, "Check the " + key.replace("_"," ") + " field.")
    return value


def number(key, maximum=2147483647):
    value = field(key,10)
    if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= maximum:
        abort(400,"Enter a positive integer within the allowed range.")
    return int(value)


def money(key, minimum=Decimal("0")):
    try:
        value = Decimal(field(key,14))
        if not value.is_finite() or not minimum <= value <= Decimal("9999999999.99") or value.as_tuple().exponent < -2:
            raise ValueError
        return value
    except (InvalidOperation,ValueError):
        abort(400,"Enter a valid amount with at most two decimal places.")


def day(key):
    try:
        return date.fromisoformat(field(key,10))
    except ValueError:
        abort(400, "Enter a valid date.")


def locked(model, key):
    return model.query.filter_by(id=key).with_for_update().populate_existing().first_or_404()


def finish(row, action, endpoint, **kwargs):
    db.session.add(row)
    db.session.flush()
    log_action(action, type(row).__name__, row.id)
    db.session.commit()
    flash(action, "success")
    return redirect(url_for("ops."+endpoint,**kwargs))


@bp.errorhandler(IntegrityError)
def conflict(error):
    db.session.rollback()
    return "Conflicting record. Refresh and check your entries.",409


def operator():
    return current_user.has_permission("assets.manage")


def require_operator():
    if not operator():
        abort(403)


def setup(app):
    from . import models, identity, desk, inventory, intelligence
    identity.configure(app)
    intelligence.configure(app)
    from . import assurance
    assurance.configure(app)
    app.register_blueprint(bp)
