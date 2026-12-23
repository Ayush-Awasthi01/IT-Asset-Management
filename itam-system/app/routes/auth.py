from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from flask import abort
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_

from app.extensions import db
from app.forms import LoginForm
from app.models import User
from app.services.audit import log_action

bp = Blueprint("auth", __name__)
attempts = defaultdict(deque)
guard = Lock()


@bp.route("/")
def root():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = LoginForm()
    if form.validate_on_submit():
        key = (request.remote_addr, form.username.data.lower())
        with guard:
            now = monotonic()
            if len(attempts) > 5000:
                for old in list(attempts):
                    if not attempts[old] or attempts[old][-1] < now - 300:
                        attempts.pop(old)
                if len(attempts) > 5000:
                    abort(429)
            bucket = attempts[key]
            while bucket and bucket[0] < now - 300:
                bucket.popleft()
            if len(bucket) >= 10:
                abort(429)
            bucket.append(now)
        user = User.query.filter(
            or_(User.username == form.username.data, User.email == form.username.data)
        ).first()
        if user and user.check_password(form.password.data) and user.active:
            with guard:
                attempts.pop(key, None)
            login_user(user, remember=form.remember.data)
            log_action("Login", "User", user.username, user=user)
            db.session.commit()
            flash("Signed in successfully.", "success")
            return redirect(url_for("dashboard.index"))
        flash("Invalid credentials or inactive account.", "danger")
    return render_template("auth/login.html", form=form)


@bp.route("/password", methods=["GET", "POST"])
@login_required
def password():
    if request.method == "POST":
        new = request.form.get("new", "")
        if not current_user.check_password(request.form.get("current", "")):
            flash("Current password is incorrect.", "danger")
        elif not 12 <= len(new) <= 128 or new != request.form.get("repeat") or current_user.check_password(new):
            flash("Choose a different password and confirm both entries match.", "danger")
        else:
            current_user.set_password(new)
            current_user.must_change_password = False
            log_action("Password changed", "User", current_user.id)
            db.session.commit()
            logout_user()
            flash("Password updated. Sign in again.", "success")
            return redirect(url_for("auth.login"))
    return render_template("auth/password.html")


@bp.post("/logout")
@login_required
def logout():
    username = current_user.username
    log_action("Logout", "User", username)
    db.session.commit()
    logout_user()
    flash("Signed out.", "info")
    return redirect(url_for("auth.login"))
