import base64
import hashlib
from datetime import datetime, timedelta
from io import BytesIO
import os
import secrets
import time

from authlib.integrations.flask_client import OAuth
from cryptography.fernet import Fernet
from flask import abort, current_app, session, request, redirect, url_for, render_template, flash
from flask_login import current_user, login_user, logout_user
import pyotp
import qrcode

from . import bp, db, field
from .models import Device, Profile
from app.models import User, SystemSetting, Notification
from app.services.audit import log_action
from app.services.notifications import notify_user
from app.limits import count_attempt


def configure(app):
    oauth = OAuth(app)
    providers = {}
    for name, issuer in [("google","https://accounts.google.com"),
                         ("entra","https://login.microsoftonline.com/"+os.getenv("ENTRA_TENANT","")+"/v2.0")]:
        key = os.getenv(name.upper()+"_CLIENT_ID")
        secret = os.getenv(name.upper()+"_CLIENT_SECRET")
        if key and secret and os.getenv("PUBLIC_ORIGIN","").startswith("https://") and (name=="google" or os.getenv("ENTRA_TENANT")):
            providers[name] = oauth.register(name, client_id=key, client_secret=secret,
                server_metadata_url=issuer+"/.well-known/openid-configuration",
                client_kwargs={"scope":"openid profile email","code_challenge_method":"S256"})
    app.extensions["ops_sso"] = providers

    @app.context_processor
    def display():
        brand = None
        if current_user.is_authenticated:
            brand = SystemSetting.query.filter_by(key="company_brand").first()
        return dict(providers=providers,company_brand=brand.value[:36] if brand else "AssetOps")


def cipher():
    key = os.getenv("MFA_ENCRYPTION_KEY")
    if not key and current_app.testing:
        key = current_app.config.setdefault("TEST_FACTOR_KEY",Fernet.generate_key())
    if not key:
        abort(503,"Configure MFA_ENCRYPTION_KEY before enrolling.")
    return Fernet(key)


def profile(uid, lock=False):
    q = Profile.query.filter_by(user_id=uid)
    return q.with_for_update().populate_existing().first() if lock else q.first()


def verify(p, code, enrollment=False):
    step = int(time.time())//30
    if not p or not code.isascii() or not code.isdecimal() or len(code)!=6:
        return False
    encrypted = p.pending if enrollment else p.factor
    if not encrypted or (p.last_step or 0)>=step:
        return False
    if not pyotp.TOTP(cipher().decrypt(encrypted.encode()).decode()).verify(code, for_time=step*30):
        return False
    p.last_step=step
    return True


def begin(user, remember=False):
    session.clear()
    p = profile(user.id)
    if user.role.name=="Employee" and (not p or not p.employee or p.employee.is_deleted or p.employee.employment_status not in {"Active","Transferred","On Leave"}):
        abort(403,"An active employee link is required.")
    if p and p.factor:
        session["challenge"] = [user.id, time.time(), remember, hashlib.sha256(user.session_key.encode()).hexdigest()]
        return redirect(url_for("ops.challenge"))
    return sign_in(user, remember)


def sign_in(user, remember):
    session.clear()
    session.permanent = True
    if not user.session_key:
        user.revoke_sessions()
    token = secrets.token_hex(32)
    session["device"] = token
    agent = request.user_agent.string[:180]
    known = Device.query.filter_by(user_id=user.id,ip=request.remote_addr,agent=agent).first()
    if not known:
        notify_user(user,"New sign-in","New device or address: "+(request.remote_addr or "Unknown"),"warning","/ops/security")
    db.session.add(Device(token=token,user_id=user.id,ip=request.remote_addr,agent=agent,
                          expires=datetime.utcnow()+timedelta(hours=8 if remember else 4)))

    login_user(user,remember=False)
    log_action("Login","User",user.username,user=user)
    db.session.commit()
    flash("Signed in successfully.","success")
    return redirect(url_for("dashboard.index" if user.has_permission("dashboard.view") else "ops.portal"))


@bp.route("/challenge", methods=["GET","POST"])
def challenge():
    pending = session.get("challenge")
    if current_user.is_authenticated:
        return redirect(url_for("auth.root"))
    if not pending or time.time()-pending[1]>180:
        session.clear()
        return redirect(url_for("auth.login"))
    if request.method=="POST":
        user = db.session.get(User,pending[0])
        if not user or not user.active or not user.session_key or hashlib.sha256(user.session_key.encode()).hexdigest()!=pending[3]:
            abort(403)
        count_attempt(user.username)
        if verify(profile(user.id,True),field("code",6)):
            return sign_in(user,pending[2])
        flash("Invalid or already used code. Wait for the next code.","danger")
    return render_template("ops/challenge.html")


@bp.route("/security",methods=["GET","POST"])
def security():
    p = profile(current_user.id) or Profile(user_id=current_user.id)
    if request.method=="POST":
        action = field("action")
        count_attempt(current_user.username)
        if len(request.form.get("password",""))>256 or not current_user.check_password(request.form.get("password","")):
            abort(403)
        p = profile(current_user.id,True) or p
        if action=="setup" and not p.factor:
            session["setup_started"]=time.time()
            p.pending=cipher().encrypt(pyotp.random_base32().encode()).decode()
        elif action=="enable" and (p.factor or session.get("setup_started",0)<=time.time()-600):
            abort(403)
        elif action in {"enable","disable"} and verify(p,field("code",6),action=="enable"):
            p.factor=p.pending if action=="enable" else None
            p.pending=None
            current_user.revoke_sessions()
            Device.query.filter_by(user_id=current_user.id).update({"revoked":True})
        elif action=="revoke":
            d=Device.query.filter_by(user_id=current_user.id,id=request.form.get("device",type=int)).first_or_404()
            d.revoked=True
        else:
            abort(400,"Invalid action or code. Use a fresh authenticator code.")
        db.session.add(p)
        log_action("Security "+action,"User",current_user.id)
        db.session.commit()
        if action in {"enable","disable"}:
            logout_user()
            flash("Security settings changed. Sign in again with a fresh code if enabled.","success")
            return redirect(url_for("auth.login"))
        return redirect(url_for("ops.security"))
    qr = None
    if p.pending and session.get("setup_started",0)>time.time()-600:
        uri=pyotp.TOTP(cipher().decrypt(p.pending.encode()).decode()).provisioning_uri(current_user.username,issuer_name="AssetOps")
        buf=BytesIO()
        qrcode.make(uri).save(buf,format="PNG")
        qr=base64.b64encode(buf.getvalue()).decode()
    devices=Device.query.filter_by(user_id=current_user.id,revoked=False).filter(Device.expires>datetime.utcnow()).order_by(Device.id.desc()).all()
    return render_template("ops/security.html",p=p,qr=qr,devices=devices)


@bp.get("/sso/<name>")
def sso(name):
    provider=current_app.extensions["ops_sso"].get(name)
    if not provider:
        abort(404)
    return provider.authorize_redirect(os.environ["PUBLIC_ORIGIN"].rstrip("/")+"/ops/callback/"+name)


@bp.get("/callback/<name>")
def callback(name):
    provider=current_app.extensions["ops_sso"].get(name)
    if not provider:
        abort(404)
    from authlib.integrations.base_client.errors import OAuthError
    from requests import RequestException
    try:
        token=provider.authorize_access_token()
    except (OAuthError,RequestException,ValueError):
        abort(403,"Unable to verify sign-in.")
    claims=token.get("userinfo") or {}
    if not claims.get("sub") or not token.get("id_token"):
        abort(403)
    p=Profile.query.filter_by(provider=name,subject=claims["sub"]).first()
    if not p or not p.user.active:
        abort(403)
    return begin(p.user)


@bp.get("/unread")
def unread():
    return {"count":Notification.query.filter_by(user_id=current_user.id,read_at=None).count()}
