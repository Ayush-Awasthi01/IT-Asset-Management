import smtplib
from email.message import EmailMessage

from flask import current_app

from app.extensions import db
from app.models import Notification, User


def notify_user(user, title, message, notification_type="info", link=None, email=False):
    if user is None:
        return None
    notification = Notification(
        user_id=user.id,
        title=title,
        message=message,
        notification_type=notification_type,
        link=link,
    )
    db.session.add(notification)
    if email:
        send_email(user.email, title, message)
    return notification


def notify_permission(permission_name, title, message, notification_type="info", link=None):
    users = User.query.join(User.role).filter(User.active.is_(True)).all()
    created = []
    for user in users:
        if user.has_permission(permission_name):
            created.append(notify_user(user, title, message, notification_type, link))
    return created


def send_email(to_address, subject, body):
    app = current_app._get_current_object()
    server = app.config.get("MAIL_SERVER")
    username = app.config.get("MAIL_USERNAME")
    password = app.config.get("MAIL_PASSWORD")
    if not server or not username or not password:
        return False

    message = EmailMessage()
    message["From"] = username
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(server, app.config.get("MAIL_PORT", 587), timeout=10) as smtp:
        if app.config.get("MAIL_USE_TLS", True):
            smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(message)
    return True
