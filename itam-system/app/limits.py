"""Fixed-window counters shared by all workers on the application database."""
import hmac
import time
from flask import current_app, request, abort
from app.extensions import db


class Limit(db.Model):
    __tablename__ = "login_limits"
    bucket = db.Column(db.String(64), primary_key=True)
    expires = db.Column(db.Integer, index=True, nullable=False)
    hits = db.Column(db.Integer, nullable=False)


def count_attempt(username):
    if db.engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    now = int(time.time())
    secret = current_app.secret_key.encode()
    blocked = False
    db.session.execute(db.delete(Limit).where(Limit.expires <= now))
    for label, limit in [(f"ip:{request.remote_addr}",60), (f"user:{username.strip().casefold()}",12)]:
        key = hmac.digest(secret, label.encode(), "sha256").hex()
        stmt = insert(Limit).values(bucket=key, hits=1, expires=now+300)
        stmt = stmt.on_conflict_do_update(index_elements=[Limit.bucket], set_={"hits":Limit.hits+1})
        hits = db.session.scalar(stmt.returning(Limit.hits))
        blocked |= hits > limit
    db.session.commit()
    if blocked:
        abort(429, "Too many attempts. Try again in five minutes.")
