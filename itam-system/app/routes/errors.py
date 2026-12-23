from flask import render_template


def register_error_handlers(app):
    from app.services.lifecycle import BusinessRuleError
    from app.extensions import db
    from flask import flash, redirect, url_for

    @app.errorhandler(BusinessRuleError)
    def invalid_change(error):
        db.session.rollback()
        flash(str(error), "danger")
        return redirect(url_for("dashboard.index"))

    for code in (400, 401, 403, 404, 409, 413, 429, 500):
        app.register_error_handler(code, _render_error)


def _render_error(error):
    code = getattr(error, "code", 500)
    return render_template("errors/error.html", error=error, code=code), code
