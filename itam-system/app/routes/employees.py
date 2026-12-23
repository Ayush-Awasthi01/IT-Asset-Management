from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import EmployeeForm, EmployeeTransferForm, ResignationForm
from app.models import AssetAssignment, AssetReturn, AssetTransfer, Department, Employee, EmployeeTransfer, Location, Unit
from app.routes.helpers import assign_employee_choices, assign_employee_transfer_choices, flash_form_errors
from app.services.audit import log_action, snapshot
from app.services.lifecycle import BusinessRuleError, resign_employee, transfer_employee
from app.services.reports import employee_clearance_pdf
from app.utils.decorators import permission_required, permissions_any
from app.utils.files import save_upload

bp = Blueprint("employees", __name__, url_prefix="/employees")


@bp.route("/")
@permissions_any("employees.view", "employees.manage")
def index():
    query = Employee.query.filter_by(is_deleted=False)
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Employee.employee_id.ilike(pattern),
                Employee.full_name.ilike(pattern),
                Employee.email.ilike(pattern),
            )
        )
    if status:
        query = query.filter_by(employment_status=status)
    pagination = query.order_by(Employee.full_name).paginate(
        page=request.args.get("page", 1, type=int), per_page=15, error_out=False
    )
    return render_template("employees/list.html", pagination=pagination, search=search, status=status)


@bp.route("/create", methods=["GET", "POST"])
@permission_required("employees.manage")
def create():
    form = EmployeeForm()
    assign_employee_choices(form)
    if form.validate_on_submit():
        employee = Employee()
        apply_employee_form(employee, form)
        try:
            db.session.add(employee)
            db.session.flush()
            log_action("Employee created", "Employee", employee.employee_id, new_value=snapshot(employee, ["employee_id", "full_name", "employment_status"]), user=current_user)
            db.session.commit()
            flash("Employee created.", "success")
            return redirect(url_for("employees.detail", employee_id=employee.id))
        except IntegrityError:
            db.session.rollback()
            flash("Employee ID or email already exists.", "danger")
    else:
        flash_form_errors(form)
    return render_template("employees/form.html", form=form, title="New employee")


@bp.route("/<int:employee_id>")
@permissions_any("employees.view", "employees.manage")
def detail(employee_id):
    employee = Employee.query.filter_by(id=employee_id, is_deleted=False).first_or_404()
    current_assignments = AssetAssignment.query.filter_by(employee_id=employee.id, active=True).all()
    assignments = AssetAssignment.query.filter_by(employee_id=employee.id).order_by(AssetAssignment.assignment_date.desc()).all()
    returns = AssetReturn.query.filter_by(employee_id=employee.id).order_by(AssetReturn.return_date.desc()).all()
    transfers = EmployeeTransfer.query.filter_by(employee_id=employee.id).order_by(EmployeeTransfer.transfer_date.desc()).all()
    asset_transfers = (
        AssetTransfer.query.filter(
            or_(AssetTransfer.previous_employee_id == employee.id, AssetTransfer.new_employee_id == employee.id)
        )
        .order_by(AssetTransfer.transfer_date.desc())
        .all()
    )
    resignation_form = ResignationForm()
    transfer_form = EmployeeTransferForm()
    assign_employee_transfer_choices(transfer_form)
    return render_template(
        "employees/detail.html",
        employee=employee,
        current_assignments=current_assignments,
        assignments=assignments,
        returns=returns,
        transfers=transfers,
        asset_transfers=asset_transfers,
        resignation_form=resignation_form,
        transfer_form=transfer_form,
    )


@bp.route("/<int:employee_id>/edit", methods=["GET", "POST"])
@permission_required("employees.manage")
def edit(employee_id):
    employee = Employee.query.filter_by(id=employee_id, is_deleted=False).first_or_404()
    form = EmployeeForm(obj=employee)
    assign_employee_choices(form)
    if form.validate_on_submit():
        if (employee.unit_id,employee.location_id,employee.department_id) != (form.unit_id.data,form.location_id.data,form.department_id.data) or (employee.employment_status != "Resigned" and form.employment_status.data == "Resigned"):
            flash("Use Transfer or Resign to preserve employee history.", "warning")
            return redirect(url_for("employees.detail", employee_id=employee.id))
        old = snapshot(employee, ["employee_id", "full_name", "employment_status", "unit_id", "location_id"])
        apply_employee_form(employee, form)
        try:
            log_action("Employee updated", "Employee", employee.employee_id, old_value=old, new_value=snapshot(employee, ["employee_id", "full_name", "employment_status", "unit_id", "location_id"]), user=current_user)
            db.session.commit()
            flash("Employee updated.", "success")
            return redirect(url_for("employees.detail", employee_id=employee.id))
        except IntegrityError:
            db.session.rollback()
            flash("Employee ID or email already exists.", "danger")
    else:
        flash_form_errors(form)
    return render_template("employees/form.html", form=form, title=f"Edit {employee.full_name}", employee=employee)


@bp.route("/<int:employee_id>/resign", methods=["POST"])
@permission_required("employees.manage")
def resign(employee_id):
    employee = Employee.query.filter_by(id=employee_id, is_deleted=False).first_or_404()
    form = ResignationForm()
    if form.validate_on_submit():
        try:
            pending = resign_employee(employee, form.exit_date.data, form.exit_reason.data, current_user)
            db.session.commit()
            flash(f"Employee marked resigned. Pending returns: {pending}.", "warning" if pending else "success")
        except BusinessRuleError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    else:
        flash_form_errors(form)
    return redirect(url_for("employees.detail", employee_id=employee.id))


@bp.route("/<int:employee_id>/transfer", methods=["POST"])
@permission_required("employees.manage")
def transfer(employee_id):
    employee = Employee.query.filter_by(id=employee_id, is_deleted=False).first_or_404()
    form = EmployeeTransferForm()
    assign_employee_transfer_choices(form)
    if form.validate_on_submit():
        transfer_employee(
            employee,
            new_department=db.session.get(Department, form.new_department_id.data) if form.new_department_id.data else None,
            new_designation=form.new_designation.data,
            new_unit=db.session.get(Unit, form.new_unit_id.data) if form.new_unit_id.data else None,
            new_location=db.session.get(Location, form.new_location_id.data) if form.new_location_id.data else None,
            transfer_date=form.transfer_date.data,
            assets_move_with_employee=form.assets_move_with_employee.data,
            remarks=form.remarks.data,
            actor=current_user,
        )
        db.session.commit()
        flash("Employee transfer recorded.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("employees.detail", employee_id=employee.id))


@bp.route("/<int:employee_id>/clearance.pdf")
@permissions_any("employees.view", "reports.view")
def clearance_pdf(employee_id):
    employee = Employee.query.filter_by(id=employee_id, is_deleted=False).first_or_404()
    return send_file(
        employee_clearance_pdf(employee),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{employee.employee_id}-clearance.pdf",
    )


def apply_employee_form(employee, form):
    employee.employee_id = form.employee_id.data.strip()
    employee.first_name = form.first_name.data.strip()
    employee.last_name = form.last_name.data.strip()
    employee.mark_name()
    employee.email = form.email.data.strip().lower()
    employee.phone = form.phone.data
    employee.employee_type = form.employee_type.data
    employee.department_id = form.department_id.data
    employee.designation = form.designation.data
    employee.manager_id = form.manager_id.data
    employee.company_id = form.company_id.data
    employee.unit_id = form.unit_id.data
    employee.location_id = form.location_id.data
    employee.floor = form.floor.data
    employee.seat = form.seat.data
    employee.joining_date = form.joining_date.data
    employee.exit_date = form.exit_date.data
    employee.employment_status = form.employment_status.data
    employee.exit_reason = form.exit_reason.data
    employee.notes = form.notes.data
    if form.profile_photo.data:
        employee.profile_photo = save_upload(form.profile_photo.data, "employee-photos")
