from io import BytesIO
from pathlib import Path

from flask import abort, redirect, request, send_file, send_from_directory, url_for
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf
from sqlalchemy import event, select, text
from sqlalchemy.orm import Session, with_loader_criteria
from flask import has_request_context

from app.extensions import db
from app.models import (Asset, Employee, AssetAssignment, AssetReturn, AssetTransfer,
                        MaintenanceRecord, AssetHistory, EmployeeTransfer, Unit,
                        Department, Location, Document)


@event.listens_for(Session, "do_orm_execute")
def scope_queries(state):
    if not state.is_select or not has_request_context():
        return
    unit = request.environ.get("assetops.unit")
    if unit is None:
        return
    assets = select(Asset.id).where(Asset.current_unit_id == unit)
    rules = {
        Asset: Asset.current_unit_id == unit, Employee: Employee.unit_id == unit,
        Unit: Unit.id == unit, Location: Location.unit_id == unit,
        Department: Department.unit_id == unit,
        AssetHistory: (AssetHistory.unit_id == unit) & AssetHistory.asset_id.in_(assets),
        AssetAssignment: (AssetAssignment.unit_id == unit) & AssetAssignment.asset_id.in_(assets),
        AssetReturn: AssetReturn.asset_id.in_(assets) & AssetReturn.asset_id.in_(select(AssetAssignment.asset_id).where(
            AssetAssignment.id == AssetReturn.assignment_id, AssetAssignment.unit_id == unit)),
        MaintenanceRecord: MaintenanceRecord.asset_id.in_(assets),
        AssetTransfer: (AssetTransfer.previous_unit_id == unit) & (AssetTransfer.new_unit_id == unit) & AssetTransfer.asset_id.in_(assets),
        EmployeeTransfer: (EmployeeTransfer.previous_unit_id == unit) & (EmployeeTransfer.new_unit_id == unit),
    }
    state.statement = state.statement.options(*(
        with_loader_criteria(model, condition, include_aliases=True, propagate_to_loaders=False)
        for model, condition in rules.items()
    ))


def install(app):
    @app.before_request
    def guard():
        if any(len(key)>80 or len(value)>256 for key,value in request.args.items(multi=True)):
            abort(400)
        if request.endpoint in {"static","health","auth.logout"}:
            return
        if not current_user.is_authenticated:
            if request.endpoint not in {"auth.root","auth.login","ops.challenge","ops.sso","ops.callback",None}:
                return app.login_manager.unauthorized()
            return
        if current_user.is_authenticated:
            from flask import session
            from datetime import datetime
            from flask_login import logout_user
            from app.operations.models import Device
            active = Device.query.filter_by(user_id=current_user.id, token=session.get("device"), revoked=False).filter(Device.expires>datetime.utcnow()).first()
            if not active:
                logout_user()
                return redirect(url_for("auth.login"))
            if request.endpoint == "auth.password":
                return
            if request.endpoint in {"admin.users","admin.edit_user","admin.roles","admin.edit_role"} and current_user.role.name != "Super Admin":
                abort(403)
            if current_user.must_change_password:
                return redirect(url_for("auth.password"))
            if request.method in {"POST","PUT","PATCH","DELETE"} and request.endpoint in {
                "workflows.create_assignment","workflows.create_transfer","api.api_assign","api.api_transfer",
                "employees.transfer","assets.create","assets.edit","imports.index","api.delete_asset"}:
                from app.models import SystemSetting
                policy = SystemSetting.query.filter_by(key="require_approval",value="true").first()
                if policy:
                    if request.endpoint in {"assets.create","assets.edit"} and request.form.get("current_status")!="Disposed":
                        pass
                    elif request.endpoint=="imports.index" and request.form.get("kind")!="assets":
                        pass
                    elif request.endpoint=="employees.transfer" and not request.form.get("assets_move_with_employee"):
                        pass
                    else:
                        abort(403,"Approval required. Submit a request in Purchases & approvals.")
            if current_user.role.name=="Employee":
                from app.operations.identity import profile
                p=profile(current_user.id)
                if not p or not p.employee or p.employee.is_deleted or p.employee.employment_status not in {"Active","Transferred","On Leave"}:
                    logout_user()
                    abort(403)
            if current_user.role.name=="Employee" and request.endpoint not in {
                "ops.portal","ops.tickets","ops.security","ops.unread","admin.notifications",
                "admin.read_notifications","auth.root","auth.login","dashboard.index"}:
                abort(403)
            if current_user.role.name=="Employee" and request.endpoint=="dashboard.index":
                return redirect(url_for("ops.portal"))
            if current_user.role.name == "Unit Manager":
                if not current_user.unit_id or (request.endpoint not in {"admin.read_notifications","ops.security","ops.tickets","ops.assistant"} and request.method not in {"GET", "HEAD"}):
                    abort(403)
                request.environ["assetops.unit"] = current_user.unit_id

    @app.after_request
    def protect(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'; connect-src 'self'"
        )
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()" if request.endpoint=="ops.audits" else "camera=(), microphone=(), geolocation=()"
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=86400"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/health")
    def health():
        db.session.execute(text("SELECT 1 FROM users LIMIT 1"))
        return {"status": "ok"}

    @app.get("/api/csrf")
    @login_required
    def token():
        return {"csrf_token": generate_csrf()}

    @app.get("/uploads/<path:filename>")
    @login_required
    def uploaded_file(filename):
        key = "uploads/" + filename
        if filename.startswith("employee-photos/"):
            if not current_user.has_permission("employees.view"):
                abort(403)
            Employee.query.filter_by(is_deleted=False).filter(Employee.profile_photo.in_([key, key.replace("/", chr(92))])).first_or_404()
        else:
            if not current_user.has_permission("assets.view"):
                abort(403)
            AssetReturn.query.filter(AssetReturn.photos_path.in_([key, key.replace("/", chr(92))])).first_or_404()
        doc = db.session.get(Document, key)
        if doc:
            return send_file(BytesIO(doc.content), download_name=Path(filename).name, as_attachment=True)
        return send_from_directory(Path(app.config["UPLOAD_FOLDER"]).resolve(), filename, as_attachment=True)
