from flask import session
from app.limits import count_attempt
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_

from app.extensions import db
from app.forms import LoginForm
from app.models import User
from app.services.audit import log_action

bp = Blueprint("auth", __name__)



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
        count_attempt(form.username.data)
        user = User.query.filter(
            or_(User.username == form.username.data, User.email == form.username.data)
        ).first()
        if user and user.check_password(form.password.data) and user.active:
            session.clear()
            session.permanent = True
            if not user.session_key:
                user.revoke_sessions()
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
        count_attempt(current_user.username)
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
    current_user.revoke_sessions()
    log_action("Logout", "User", username)
    db.session.commit()
    logout_user()
    flash("Signed out.", "info")
    return redirect(url_for("auth.login"))
