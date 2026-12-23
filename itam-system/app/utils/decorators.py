from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def permission_required(permission_name):
    def decorator(func):
        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):
            if not current_user.has_permission(permission_name):
                abort(403)
            return func(*args, **kwargs)

        return wrapper

    return decorator


def permissions_any(*permission_names):
    def decorator(func):
        @wraps(func)
        @login_required
        def wrapper(*args, **kwargs):
            if not any(current_user.has_permission(permission) for permission in permission_names):
                abort(403)
            return func(*args, **kwargs)

        return wrapper

    return decorator
