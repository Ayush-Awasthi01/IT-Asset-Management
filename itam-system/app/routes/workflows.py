from flask import request, Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import AssignmentForm, MaintenanceCompleteForm, MaintenanceForm, ReturnForm, TransferForm
from app.models import Asset, AssetAssignment, AssetReturn, AssetTransfer, Employee, Location, MaintenanceRecord, Unit, User
from app.routes.helpers import (
    assign_assignment_choices,
    assign_maintenance_choices,
    assign_return_choices,
    assign_transfer_choices,
    flash_form_errors,
)
from app.services.lifecycle import (
    BusinessRuleError,
    assign_asset,
    complete_maintenance,
    return_asset,
    start_maintenance,
    transfer_asset,
)
from app.utils.decorators import permission_required, permissions_any
from app.utils.files import save_upload

bp = Blueprint("workflows", __name__)


@bp.route("/assignments")
@permissions_any("assets.view", "assets.manage")
def assignments():
    rows = AssetAssignment.query.order_by(AssetAssignment.assignment_date.desc(), AssetAssignment.id.desc()).limit(300).all()
    return render_template("assignments/list.html", assignments=rows)


@bp.route("/assignments/create", methods=["GET", "POST"])
@permission_required("assets.manage")
def create_assignment():
    form = AssignmentForm()
    assign_assignment_choices(form)
    if request.method == "GET" and request.args.get("asset_id", type=int):
        selected = request.args.get("asset_id", type=int)
        if selected not in dict(form.asset_id.choices):
            flash("This asset isn't eligible for this action.", "warning")
            return redirect(url_for("assets.detail", asset_id=selected))
        form.asset_id.data = selected
        if hasattr(form, "employee_id") and isinstance(form, ReturnForm):
            form.employee_id.data = db.session.get(Asset, selected).current_employee_id
    if form.validate_on_submit():
        try:
            asset = db.session.get(Asset, form.asset_id.data)
            employee = db.session.get(Employee, form.employee_id.data)
            assign_asset(
                asset,
                employee,
                company=employee.company,
                unit=db.session.get(Unit, form.unit_id.data) if form.unit_id.data else employee.unit,
                location=db.session.get(Location, form.location_id.data) if form.location_id.data else employee.location,
                assignment_date=form.assignment_date.data,
                expected_return_date=form.expected_return_date.data,
                accessories_summary=form.accessories_summary.data,
                remarks=form.remarks.data,
                actor=current_user,
            )
            db.session.commit()
            flash("Asset assignment confirmed.", "success")
            return redirect(url_for("assets.detail", asset_id=asset.id))
        except BusinessRuleError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    else:
        flash_form_errors(form)
    return render_template("assignments/form.html", form=form)


@bp.route("/returns")
@permissions_any("assets.view", "assets.manage")
def returns():
    rows = AssetReturn.query.order_by(AssetReturn.return_date.desc(), AssetReturn.id.desc()).limit(300).all()
    return render_template("returns/list.html", returns=rows)


@bp.route("/returns/create", methods=["GET", "POST"])
@permission_required("assets.manage")
def create_return():
    form = ReturnForm()
    assign_return_choices(form)
    if request.method == "GET" and request.args.get("asset_id", type=int):
        selected = request.args.get("asset_id", type=int)
        if selected not in dict(form.asset_id.choices):
            flash("This asset isn't eligible for this action.", "warning")
            return redirect(url_for("assets.detail", asset_id=selected))
        form.asset_id.data = selected
        if hasattr(form, "employee_id") and isinstance(form, ReturnForm):
            form.employee_id.data = db.session.get(Asset, selected).current_employee_id
    if form.validate_on_submit():
        try:
            asset = db.session.get(Asset, form.asset_id.data)
            employee = db.session.get(Employee, form.employee_id.data)
            photos_path = save_upload(form.photos.data, "return-photos") if form.photos.data else None
            return_asset(
                asset,
                employee=employee,
                return_date=form.return_date.data,
                returned_to=current_user,
                condition=form.condition.data,
                damage_description=form.damage_description.data,
                charger_returned=form.charger_returned.data,
                bag_returned=form.bag_returned.data,
                mouse_returned=form.mouse_returned.data,
                keyboard_returned=form.keyboard_returned.data,
                other_accessories=form.other_accessories.data,
                photos_path=photos_path,
                remarks=form.remarks.data,
                actor=current_user,
            )
            db.session.commit()
            flash("Return recorded.", "success")
            return redirect(url_for("assets.detail", asset_id=asset.id))
        except (BusinessRuleError, ValueError) as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    else:
        flash_form_errors(form)
    return render_template("returns/form.html", form=form)


@bp.route("/transfers")
@permissions_any("assets.view", "assets.manage")
def transfers():
    rows = AssetTransfer.query.order_by(AssetTransfer.transfer_date.desc(), AssetTransfer.id.desc()).limit(300).all()
    return render_template("transfers/list.html", transfers=rows)


@bp.route("/transfers/create", methods=["GET", "POST"])
@permission_required("assets.manage")
def create_transfer():
    form = TransferForm()
    assign_transfer_choices(form)
    if request.method == "GET" and request.args.get("asset_id", type=int):
        selected = request.args.get("asset_id", type=int)
        if selected not in dict(form.asset_id.choices):
            flash("This asset isn't eligible for this action.", "warning")
            return redirect(url_for("assets.detail", asset_id=selected))
        form.asset_id.data = selected
        if hasattr(form, "employee_id") and isinstance(form, ReturnForm):
            form.employee_id.data = db.session.get(Asset, selected).current_employee_id
    if form.validate_on_submit():
        try:
            asset = db.session.get(Asset, form.asset_id.data)
            transfer_asset(
                asset,
                new_employee=db.session.get(Employee, form.new_employee_id.data) if form.new_employee_id.data else None,
                new_unit=db.session.get(Unit, form.new_unit_id.data) if form.new_unit_id.data else None,
                new_location=db.session.get(Location, form.new_location_id.data) if form.new_location_id.data else None,
                transfer_date=form.transfer_date.data,
                reason=form.reason.data,
                requested_by=current_user,
                approved_by=db.session.get(User, form.approved_by_id.data) if form.approved_by_id.data else None,
                remarks=form.remarks.data,
                actor=current_user,
            )
            db.session.commit()
            flash("Transfer recorded.", "success")
            return redirect(url_for("assets.detail", asset_id=asset.id))
        except BusinessRuleError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    else:
        flash_form_errors(form)
    return render_template("transfers/form.html", form=form)


@bp.route("/maintenance")
@permissions_any("assets.view", "assets.manage")
def maintenance():
    rows = MaintenanceRecord.query.order_by(MaintenanceRecord.created_at.desc()).limit(300).all()
    complete_form = MaintenanceCompleteForm()
    return render_template("maintenance/list.html", records=rows, complete_form=complete_form)


@bp.route("/maintenance/create", methods=["GET", "POST"])
@permission_required("assets.manage")
def create_maintenance():
    form = MaintenanceForm()
    assign_maintenance_choices(form)
    if request.method == "GET" and request.args.get("asset_id", type=int):
        selected = request.args.get("asset_id", type=int)
        if selected not in dict(form.asset_id.choices):
            flash("This asset isn't eligible for this action.", "warning")
            return redirect(url_for("assets.detail", asset_id=selected))
        form.asset_id.data = selected
        if hasattr(form, "employee_id") and isinstance(form, ReturnForm):
            form.employee_id.data = db.session.get(Asset, selected).current_employee_id
    if form.validate_on_submit():
        asset = db.session.get(Asset, form.asset_id.data)
        start_maintenance(
            asset,
            issue=form.issue.data,
            reported_date=form.reported_date.data,
            sent_to_vendor=form.sent_to_vendor.data,
            vendor=form.vendor.data,
            repair_start=form.repair_start.data,
            repair_cost=form.repair_cost.data,
            warranty_claim=form.warranty_claim.data,
            engineer=form.engineer.data,
            remarks=form.remarks.data,
            actor=current_user,
        )
        db.session.commit()
        flash("Maintenance record opened.", "success")
        return redirect(url_for("assets.detail", asset_id=asset.id))
    else:
        flash_form_errors(form)
    return render_template("maintenance/form.html", form=form)


@bp.route("/maintenance/<int:record_id>/complete", methods=["POST"])
@permission_required("assets.manage")
def complete_repair(record_id):
    record = MaintenanceRecord.query.get_or_404(record_id)
    form = MaintenanceCompleteForm()
    if form.validate_on_submit():
        try:
            complete_maintenance(
                record,
                resolution=form.resolution.data,
                repair_end=form.repair_end.data,
                repair_cost=form.repair_cost.data,
                actor=current_user,
            )
            db.session.commit()
            flash("Maintenance completed.", "success")
        except BusinessRuleError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
    else:
        flash_form_errors(form)
    return redirect(url_for("workflows.maintenance"))
