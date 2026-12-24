from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms import (
    AccessoryForm,
    AssetCategoryForm,
    CompanyForm,
    DepartmentForm,
    LocationForm,
    RoleForm,
    SettingForm,
    UnitForm,
    UserForm,
)
from app.models import (
    Accessory,
    Asset,
    AssetCategory,
    AuditLog,
    Company,
    Department,
    Employee,
    Location,
    Notification,
    Permission,
    Role,
    SystemSetting,
    Unit,
    User,
)
from app.routes.helpers import assign_accessory_choices, flash_form_errors, role_choices
from app.services.audit import log_action, snapshot
from app.utils.decorators import permission_required, permissions_any

bp = Blueprint("admin", __name__, url_prefix="/admin")


def configure_scope(form):
    form.unit_id.choices = [(None, "No restriction")] + [(u.id, u.name) for u in Unit.query.filter_by(is_deleted=False)]
    if request.method == "POST" and form.role_id.data and not form.unit_id.data:
        role = db.session.get(Role, form.role_id.data)
        if role and role.name == "Unit Manager":
            from wtforms.validators import DataRequired
            form.unit_id.validators = [DataRequired("Choose a managed unit.")]


@bp.route("/users", methods=["GET", "POST"])
@permission_required("users.manage")
def users():
    form = UserForm()
    form.role_id.choices = role_choices()
    configure_scope(form)
    if form.validate_on_submit():
        user = User(
            username=form.username.data.strip(),
            email=form.email.data.strip().lower(),
            full_name=form.full_name.data.strip(),
            role_id=form.role_id.data,
            unit_id=form.unit_id.data,
            must_change_password=True,
            active=form.active.data,
        )
        if form.password.data:
            user.set_password(form.password.data)
        else:
            flash("An initial password is required.", "danger")
            return redirect(url_for("admin.users"))
        try:
            db.session.add(user)
            db.session.flush()
            log_action("User created", "User", user.username, new_value=snapshot(user, ["username", "email", "role_id", "active"]), user=current_user)
            db.session.commit()
            flash("User created.", "success")
            return redirect(url_for("admin.users"))
        except IntegrityError:
            db.session.rollback()
            flash("Username or email already exists.", "danger")
    elif request.method == "POST":
        flash_form_errors(form)
    rows = User.query.order_by(User.full_name).all()
    return render_template("admin/users.html", users=rows, form=form)


@bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@permission_required("users.manage")
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    form = UserForm(obj=user)
    configure_scope(form)
    form.role_id.choices = role_choices()
    if form.validate_on_submit():
        user.revoke_sessions()
        old = snapshot(user, ["username", "email", "role_id", "active"])
        user.username = form.username.data.strip()
        user.email = form.email.data.strip().lower()
        user.full_name = form.full_name.data.strip()
        user.role_id = form.role_id.data
        user.unit_id = form.unit_id.data
        user.active = form.active.data
        if form.password.data:
            user.set_password(form.password.data)
            user.must_change_password = True
        try:
            log_action("User updated", "User", user.username, old_value=old, new_value=snapshot(user, ["username", "email", "role_id", "active"]), user=current_user)
            db.session.commit()
            flash("User updated.", "success")
            return redirect(url_for("admin.users"))
        except IntegrityError:
            db.session.rollback()
            flash("Username or email already exists.", "danger")
    elif request.method == "POST":
        flash_form_errors(form)
    return render_template("admin/user_form.html", form=form, user=user)


@bp.route("/roles", methods=["GET", "POST"])
@permission_required("roles.manage")
def roles():
    form = RoleForm()
    form.permissions.choices = [(permission.id, permission.label) for permission in Permission.query.order_by(Permission.label).all()]
    if form.validate_on_submit():
        role = Role(name=form.name.data.strip(), description=form.description.data)
        role.permissions = Permission.query.filter(Permission.id.in_(form.permissions.data)).all()
        try:
            db.session.add(role)
            db.session.flush()
            log_action("Role created", "Role", role.name, new_value={"permissions": [p.name for p in role.permissions]}, user=current_user)
            db.session.commit()
            flash("Role created.", "success")
            return redirect(url_for("admin.roles"))
        except IntegrityError:
            db.session.rollback()
            flash("Role already exists.", "danger")
    elif request.method == "POST":
        flash_form_errors(form)
    rows = Role.query.order_by(Role.name).all()
    return render_template("admin/roles.html", roles=rows, form=form)


@bp.route("/roles/<int:role_id>/edit", methods=["GET", "POST"])
@permission_required("roles.manage")
def edit_role(role_id):
    role = Role.query.get_or_404(role_id)
    if role.name=="Employee":
        from flask import abort
        abort(403,"The self-service role is fixed.")
    form = RoleForm(obj=role)
    form.permissions.choices = [(permission.id, permission.label) for permission in Permission.query.order_by(Permission.label).all()]
    if request.method == "GET":
        form.permissions.data = [permission.id for permission in role.permissions]
    if form.validate_on_submit():
        old = {"name": role.name, "permissions": [permission.name for permission in role.permissions]}
        if role.name not in {"Unit Manager", "Super Admin"}:
            role.name = form.name.data.strip()
        for member in role.users:
            member.revoke_sessions()
        role.description = form.description.data
        role.permissions = Permission.query.filter(Permission.id.in_(form.permissions.data)).all()
        log_action("Role updated", "Role", role.name, old_value=old, new_value={"permissions": [p.name for p in role.permissions]}, user=current_user)
        db.session.commit()
        flash("Role updated.", "success")
        return redirect(url_for("admin.roles"))
    elif request.method == "POST":
        flash_form_errors(form)
    return render_template("admin/role_form.html", form=form, role=role)


@bp.route("/master-data", methods=["GET", "POST"])
@permission_required("settings.manage")
def master_data():
    forms = {
        "company": CompanyForm(prefix="company"),
        "unit": UnitForm(prefix="unit"),
        "location": LocationForm(prefix="location"),
        "department": DepartmentForm(prefix="department"),
        "category": AssetCategoryForm(prefix="category"),
    }
    prepare_master_forms(forms)
    if request.method == "POST":
        kind = request.form.get("kind")
        if kind not in forms:
            from flask import abort
            abort(400)
        form = forms[kind]
        if form.validate_on_submit():
            try:
                create_master_record(kind, form)
                db.session.commit()
                flash("Master data saved.", "success")
                return redirect(url_for("admin.master_data"))
            except IntegrityError:
                db.session.rollback()
                flash("A record with the same identity already exists.", "danger")
        else:
            flash_form_errors(form)
    return render_template(
        "admin/master_data.html",
        forms=forms,
        companies=Company.query.filter_by(is_deleted=False).order_by(Company.name).all(),
        units=Unit.query.filter_by(is_deleted=False).order_by(Unit.name).all(),
        locations=Location.query.filter_by(is_deleted=False).order_by(Location.name).all(),
        departments=Department.query.filter_by(is_deleted=False).order_by(Department.name).all(),
        categories=AssetCategory.query.filter_by(is_deleted=False).order_by(AssetCategory.name).all(),
    )


@bp.route("/accessories", methods=["GET", "POST"])
@permission_required("assets.manage")
def accessories():
    form = AccessoryForm()
    assign_accessory_choices(form)
    if form.validate_on_submit():
        accessory = Accessory(
            accessory_id=form.accessory_id.data.strip(),
            category=form.category.data.strip(),
            serial_number=form.serial_number.data.strip() if form.serial_number.data else None,
            brand=form.brand.data,
            model=form.model.data,
            status=form.status.data,
            current_employee_id=form.current_employee_id.data,
            current_asset_id=form.current_asset_id.data,
            purchase_date=form.purchase_date.data,
            condition=form.condition.data,
        )
        try:
            db.session.add(accessory)
            db.session.flush()
            log_action("Accessory created", "Accessory", accessory.accessory_id, new_value=snapshot(accessory, ["accessory_id", "category", "status"]), user=current_user)
            db.session.commit()
            flash("Accessory created.", "success")
            return redirect(url_for("admin.accessories"))
        except IntegrityError:
            db.session.rollback()
            flash("Accessory ID or serial number already exists.", "danger")
    elif request.method == "POST":
        flash_form_errors(form)
    rows = Accessory.query.filter_by(is_deleted=False).order_by(Accessory.accessory_id).all()
    return render_template("admin/accessories.html", accessories=rows, form=form)


@bp.route("/audit-logs")
@permission_required("audit.view")
def audit_logs():
    page = request.args.get("page", 1, type=int)
    pagination = AuditLog.query.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=30, error_out=False)
    return render_template("admin/audit_logs.html", pagination=pagination)


@bp.route("/settings", methods=["GET", "POST"])
@permission_required("settings.manage")
def settings():
    form = SettingForm()
    if form.validate_on_submit():
        if form.key.data.strip()=="require_approval" and (current_user.role.name!="Super Admin" or form.value.data not in {"true","false"}):
            from flask import abort
            abort(403)
        setting = SystemSetting.query.filter_by(key=form.key.data.strip()).first()
        old = snapshot(setting, ["key", "value"]) if setting else None
        if not setting:
            setting = SystemSetting(key=form.key.data.strip())
            db.session.add(setting)
        setting.value = form.value.data
        setting.description = form.description.data
        log_action("System setting changed", "SystemSetting", setting.key, new_value={"key":setting.key}, user=current_user)
        db.session.commit()
        flash("Setting saved.", "success")
        return redirect(url_for("admin.settings"))
    elif request.method == "POST":
        flash_form_errors(form)
    rows = SystemSetting.query.order_by(SystemSetting.key).all()
    return render_template("admin/settings.html", settings=rows, form=form)


@bp.route("/notifications")
@login_required
def notifications():
    rows = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(100).all()
    return render_template("admin/notifications.html", notifications=rows)


@bp.route("/notifications/read-all", methods=["POST"])
@login_required
def read_notifications():
    Notification.query.filter_by(user_id=current_user.id, read_at=None).update({"read_at": datetime.utcnow()})
    db.session.commit()
    flash("Notifications marked as read.", "success")
    return redirect(url_for("admin.notifications"))


def prepare_master_forms(forms):
    companies = [(company.id, company.name) for company in Company.query.filter_by(is_deleted=False).order_by(Company.name).all()]
    units = [(unit.id, f"{unit.name} ({unit.company.name})") for unit in Unit.query.filter_by(is_deleted=False).order_by(Unit.name).all()]
    locations = [(None, "No parent")] + [
        (location.id, location.display_name()) for location in Location.query.filter_by(is_deleted=False).order_by(Location.name).all()
    ]
    for form in forms.values():
        if hasattr(form, "company_id"):
            form.company_id.choices = [(None, "Select company")] + companies if form.company_id.coerce.__name__ == "nullable_int" else companies
        if hasattr(form, "unit_id"):
            form.unit_id.choices = [(None, "Select unit")] + units if form.unit_id.coerce.__name__ == "nullable_int" else units
        if hasattr(form, "parent_id"):
            form.parent_id.choices = locations


def create_master_record(kind, form):
    if kind == "company":
        record = Company(name=form.name.data.strip(), legal_name=form.legal_name.data, notes=form.notes.data)
        db.session.add(record)
        db.session.flush()
        log_action("Company created", "Company", record.name, user=current_user)
    elif kind == "unit":
        record = Unit(company_id=form.company_id.data, name=form.name.data.strip(), code=form.code.data, notes=form.notes.data)
        db.session.add(record)
        db.session.flush()
        log_action("Unit created", "Unit", record.name, user=current_user)
    elif kind == "location":
        record = Location(
            unit_id=form.unit_id.data,
            parent_id=form.parent_id.data,
            name=form.name.data.strip(),
            location_type=form.location_type.data,
            office=form.office.data,
            building=form.building.data,
            floor=form.floor.data,
            seat=form.seat.data,
            city=form.city.data,
            state=form.state.data,
            country=form.country.data,
            notes=form.notes.data,
        )
        db.session.add(record)
        db.session.flush()
        log_action("Location created", "Location", record.name, user=current_user)
    elif kind == "department":
        record = Department(company_id=form.company_id.data, unit_id=form.unit_id.data, name=form.name.data.strip(), code=form.code.data)
        db.session.add(record)
        db.session.flush()
        log_action("Department created", "Department", record.name, user=current_user)
    elif kind == "category":
        record = AssetCategory(name=form.name.data.strip(), description=form.description.data)
        db.session.add(record)
        db.session.flush()
        log_action("Asset category created", "AssetCategory", record.name, user=current_user)
