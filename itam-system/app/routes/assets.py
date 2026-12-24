from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import AssetForm
from app.services.lifecycle import add_history, lock_asset
from app.models import Asset
from app.routes.helpers import assign_asset_choices, flash_form_errors
from app.services.audit import log_action, snapshot
from app.utils.decorators import permission_required, permissions_any
from app.utils.qrcodes import asset_qr_bytes

bp = Blueprint("assets", __name__, url_prefix="/assets")


@bp.route("/")
@permissions_any("assets.view", "assets.manage")
def index():
    query = Asset.query.filter_by(is_deleted=False)
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Asset.asset_id.ilike(pattern),
                Asset.asset_tag.ilike(pattern),
                Asset.serial_number.ilike(pattern),
                Asset.ip_address.ilike(pattern),
                Asset.hostname.ilike(pattern),
                Asset.mac_address.ilike(pattern),
            )
        )
    if status:
        query = query.filter_by(current_status=status)
    if request.args.get("labels"):
        return render_template("assets/labels.html", assets=query.order_by(Asset.asset_id).all())
    pagination = query.order_by(Asset.asset_id).paginate(
        page=request.args.get("page", 1, type=int), per_page=15, error_out=False
    )
    return render_template("assets/list.html", pagination=pagination, search=search, status=status)


@bp.route("/create", methods=["GET", "POST"])
@permission_required("assets.manage")
def create():
    form = AssetForm()
    assign_asset_choices(form)
    if form.validate_on_submit():
        if form.current_status.data == "Assigned":
            flash("Use Assign Asset to record custody.", "danger")
            return redirect(url_for("assets.create"))
        asset = Asset()
        apply_asset_form(asset, form)
        try:
            db.session.add(asset)
            db.session.flush()
            add_history(asset, "Registration", "Asset registered", unit=asset.current_unit, event_date=asset.purchase_date, actor=current_user)
            log_action("Asset created", "Asset", asset.asset_id, new_value=snapshot(asset, ["asset_id", "asset_tag", "serial_number", "current_status"]), user=current_user)
            db.session.commit()
            flash("Asset created.", "success")
            return redirect(url_for("assets.detail", asset_id=asset.id))
        except IntegrityError:
            db.session.rollback()
            flash("Asset ID, tag, or serial number already exists.", "danger")
    else:
        flash_form_errors(form)
    return render_template("assets/form.html", form=form, title="New asset")


@bp.route("/<int:asset_id>")
@permissions_any("assets.view", "assets.manage")
def detail(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    from app.operations.models import Coverage
    return render_template("assets/detail.html", asset=asset,coverage=Coverage.query.filter_by(asset_id=asset.id).first())


@bp.route("/<int:asset_id>/edit", methods=["GET", "POST"])
@permission_required("assets.manage")
def edit(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    form = AssetForm(obj=asset)
    assign_asset_choices(form)
    if form.validate_on_submit():
        lock_asset(asset)
        if (form.current_status.data != asset.current_status and (asset.active_assignment or asset.current_status == "Under Repair" or form.current_status.data == "Assigned")) or (asset.current_unit_id, asset.current_location_id) != (form.current_unit_id.data, form.current_location_id.data):
            flash("Use the assignment, transfer or repair workflow for this change.", "warning")
            return redirect(url_for("assets.detail", asset_id=asset.id))
        previous = asset.ip_address
        old = snapshot(asset, ["asset_id", "asset_tag", "serial_number", "current_status", "current_unit_id", "current_location_id"])
        apply_asset_form(asset, form)
        try:
            from app.network import record_change
            record_change(asset, previous)
            log_action("Asset updated", "Asset", asset.asset_id, old_value=old, new_value=snapshot(asset, ["asset_id", "asset_tag", "serial_number", "current_status", "current_unit_id", "current_location_id"]), user=current_user)
            db.session.commit()
            flash("Asset updated.", "success")
            return redirect(url_for("assets.detail", asset_id=asset.id))
        except IntegrityError:
            db.session.rollback()
            flash("Asset ID, tag, or serial number already exists.", "danger")
    else:
        flash_form_errors(form)
    return render_template("assets/form.html", form=form, title=f"Edit {asset.asset_id}", asset=asset)


@bp.route("/<int:asset_id>/qr.png")
@permissions_any("assets.view", "assets.manage")
def qr(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    return send_file(asset_qr_bytes(asset), mimetype="image/png")


@bp.route("/<int:asset_id>/qr-download")
@permissions_any("assets.view", "assets.manage")
def qr_download(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    return send_file(
        asset_qr_bytes(asset),
        mimetype="image/png",
        as_attachment=True,
        download_name=f"{asset.asset_id}-qr.png",
    )


@bp.route("/<int:asset_id>/qr-print")
@permissions_any("assets.view", "assets.manage")
def qr_print(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    return render_template("assets/print_qr.html", asset=asset)


def apply_asset_form(asset, form):
    asset.asset_id = form.asset_id.data.strip()
    asset.asset_tag = form.asset_tag.data.strip()
    asset.serial_number = form.serial_number.data.strip()
    asset.category_id = form.category_id.data
    asset.asset_type = form.asset_type.data
    asset.brand = form.brand.data
    asset.model = form.model.data
    asset.manufacturer = form.manufacturer.data
    asset.processor = form.processor.data
    asset.ram = form.ram.data
    asset.storage = form.storage.data
    asset.operating_system = form.operating_system.data
    asset.mac_address = form.mac_address.data
    asset.hostname = form.hostname.data
    asset.ip_address = form.ip_address.data or None
    asset.purchase_date = form.purchase_date.data
    asset.purchase_price = form.purchase_price.data
    asset.vendor = form.vendor.data
    asset.invoice_number = form.invoice_number.data
    asset.warranty_start_date = form.warranty_start_date.data
    asset.warranty_end_date = form.warranty_end_date.data
    asset.current_status = form.current_status.data
    asset.current_unit_id = form.current_unit_id.data
    asset.current_location_id = form.current_location_id.data
    asset.notes = form.notes.data
