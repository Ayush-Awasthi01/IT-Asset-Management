from app.services.audit import log_action
from app.services.lifecycle import add_history, lock_asset
from flask import abort, Blueprint, jsonify, request
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Asset, AssetCategory, Employee, Location, Unit
from app.services.lifecycle import BusinessRuleError, assign_asset, return_asset, transfer_asset
from app.utils.decorators import permission_required, permissions_any

bp = Blueprint("api", __name__)


def payload():
    data = request.get_json()
    allowed = {
        "api.create_asset": {"asset_id","asset_tag","serial_number","category_id","brand","model"},
        "api.update_asset": {"asset_tag","serial_number","brand","model","hostname","mac_address"},
        "api.api_assign": {"asset_id","employee_id","unit_id","location_id"},
        "api.api_return": {"asset_id","condition","remarks"},
        "api.api_transfer": {"asset_id","new_employee_id","new_unit_id","new_location_id","reason"},
    }
    if not isinstance(data, dict) or not data or data.keys() - allowed[request.endpoint]:
        abort(400)
    for field, value in data.items():
        if field.endswith("_id") and not (field == "asset_id" and request.endpoint == "api.create_asset"):
            if type(value) is not int or not 0 < value <= 2147483647:
                abort(400)
        elif not isinstance(value, str) or not value.strip() or len(value) > 255:
            abort(400)
        if field in Asset.__table__.columns and len(str(value)) > (getattr(Asset.__table__.columns[field].type, "length", None) or 255):
            abort(400)
    return data


@bp.get("/assets")
@permissions_any("assets.view", "assets.manage")
def assets():
    rows = Asset.query.filter_by(is_deleted=False).order_by(Asset.asset_id).limit(500).all()
    return jsonify([asset_json(asset) for asset in rows])


@bp.get("/assets/<int:asset_id>")
@permissions_any("assets.view", "assets.manage")
def asset_detail(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    return jsonify(asset_json(asset, include_history=True))


@bp.post("/assets")
@permission_required("assets.manage")
def create_asset():
    data = payload()
    if not all(data.get(k) for k in ("asset_id", "asset_tag", "serial_number", "category_id")):
        abort(400)
    category = db.session.get(AssetCategory, data.get("category_id"))
    if not category:
        return jsonify({"error": "category_id is required"}), 400
    asset = Asset(
        asset_id=data.get("asset_id"),
        asset_tag=data.get("asset_tag"),
        serial_number=data.get("serial_number"),
        category=category,
        brand=data.get("brand"),
        model=data.get("model"),
        current_status=data.get("current_status") or "Available",
    )
    try:
        db.session.add(asset)
        db.session.flush()
        add_history(asset, "Registration", "Asset registered", actor=current_user)
        log_action("Asset created", "Asset", asset.asset_id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Duplicate asset identity"}), 409
    return jsonify(asset_json(asset)), 201


@bp.put("/assets/<int:asset_id>")
@permission_required("assets.manage")
def update_asset(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    data = payload()
    log_action("Asset updated", "Asset", asset.asset_id)
    for field in ["asset_tag", "serial_number", "brand", "model", "hostname", "mac_address"]:
        if field in data:
            setattr(asset, field, data[field])
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Duplicate asset identity"}), 409
    return jsonify(asset_json(asset))


@bp.delete("/assets/<int:asset_id>")
@permission_required("assets.manage")
def delete_asset(asset_id):
    asset = Asset.query.filter_by(id=asset_id, is_deleted=False).first_or_404()
    lock_asset(asset)
    if asset.active_assignment or asset.current_status == "Under Repair":
        abort(409)
    log_action("Asset archived", "Asset", asset.asset_id)
    asset.is_deleted = True
    db.session.commit()
    return jsonify({"deleted": True})


@bp.get("/employees")
@permissions_any("employees.view", "employees.manage")
def employees():
    rows = Employee.query.filter_by(is_deleted=False).order_by(Employee.full_name).limit(500).all()
    return jsonify([employee_json(employee) for employee in rows])


@bp.get("/employees/<int:employee_id>")
@permissions_any("employees.view", "employees.manage")
def employee_detail(employee_id):
    employee = Employee.query.filter_by(id=employee_id, is_deleted=False).first_or_404()
    return jsonify(employee_json(employee, include_assets=True))


@bp.post("/assignments")
@permission_required("assets.manage")
def api_assign():
    data = payload()
    try:
        assignment = assign_asset(
            db.session.get(Asset, data["asset_id"]),
            db.session.get(Employee, data["employee_id"]),
            unit=db.session.get(Unit, data.get("unit_id")) if data.get("unit_id") else None,
            location=db.session.get(Location, data.get("location_id")) if data.get("location_id") else None,
            actor=current_user,
        )
        db.session.commit()
        return jsonify({"id": assignment.id, "asset": asset_json(assignment.asset)}), 201
    except (BusinessRuleError, KeyError, TypeError) as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400


@bp.post("/returns")
@permission_required("assets.manage")
def api_return():
    data = payload()
    try:
        record = return_asset(
            db.session.get(Asset, data["asset_id"]),
            condition=data.get("condition"),
            remarks=data.get("remarks"),
            actor=current_user,
        )
        db.session.commit()
        return jsonify({"id": record.id, "asset": asset_json(record.asset)}), 201
    except (BusinessRuleError, KeyError, TypeError) as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400


@bp.post("/transfers")
@permission_required("assets.manage")
def api_transfer():
    data = payload()
    try:
        record = transfer_asset(
            db.session.get(Asset, data["asset_id"]),
            new_employee=db.session.get(Employee, data.get("new_employee_id")) if data.get("new_employee_id") else None,
            new_unit=db.session.get(Unit, data.get("new_unit_id")) if data.get("new_unit_id") else None,
            new_location=db.session.get(Location, data.get("new_location_id")) if data.get("new_location_id") else None,
            reason=data.get("reason"),
            actor=current_user,
        )
        db.session.commit()
        return jsonify({"id": record.id, "asset": asset_json(record.asset)}), 201
    except (BusinessRuleError, KeyError, TypeError) as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400


def asset_json(asset, include_history=False):
    data = {
        "id": asset.id,
        "asset_id": asset.asset_id,
        "asset_tag": asset.asset_tag,
        "serial_number": asset.serial_number,
        "ip_address": asset.ip_address,
        "status": asset.current_status,
        "category": asset.category.name if asset.category else None,
        "brand": asset.brand,
        "model": asset.model,
        "employee": asset.current_employee.full_name if asset.current_employee else None,
        "unit": asset.current_unit.name if asset.current_unit else None,
        "location": asset.current_location.display_name() if asset.current_location else None,
    }
    if include_history:
        data["history"] = [
            {"date": item.event_date.isoformat(), "type": item.event_type, "title": item.title, "details": item.details}
            for item in asset.history_entries
        ]
    return data


def employee_json(employee, include_assets=False):
    data = {
        "id": employee.id,
        "employee_id": employee.employee_id,
        "name": employee.full_name,
        "email": employee.email,
        "status": employee.employment_status,
        "department": employee.department.name if employee.department else None,
        "unit": employee.unit.name if employee.unit else None,
        "location": employee.location.display_name() if employee.location else None,
        "clearance_status": employee.clearance_status,
    }
    if include_assets:
        data["assets"] = [asset_json(asset) for asset in employee.current_assets]
    return data
