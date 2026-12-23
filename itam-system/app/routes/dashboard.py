from datetime import date, timedelta

from flask import Blueprint, render_template, request
from sqlalchemy import extract, func

from app.extensions import db
from app.models import Asset, AssetAssignment, AssetCategory, AssetReturn, AssetTransfer, Department, Employee, Location, MaintenanceRecord, Unit
from app.utils.decorators import permission_required

bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@bp.route("/")
@permission_required("dashboard.view")
def index():
    units = Unit.query.filter_by(is_deleted=False).order_by(Unit.name).all()
    unit = request.args.get("unit", type=int)
    if unit and unit in {u.id for u in units}:
        request.environ["assetops.unit"] = unit
    stats = {
        "total_assets": Asset.query.filter_by(is_deleted=False).count(),
        "assigned": Asset.query.filter_by(is_deleted=False, current_status="Assigned").count(),
        "available": Asset.query.filter_by(is_deleted=False, current_status="Available").count(),
        "repair": Asset.query.filter_by(is_deleted=False, current_status="Under Repair").count(),
        "lost": Asset.query.filter_by(is_deleted=False, current_status="Lost").count(),
        "damaged": Asset.query.filter_by(is_deleted=False, current_status="Damaged").count(),
        "retired": Asset.query.filter_by(is_deleted=False, current_status="Retired").count(),
        "total_employees": Employee.query.filter_by(is_deleted=False).count(),
        "active_employees": Employee.query.filter_by(is_deleted=False, employment_status="Active").count(),
        "resigned_employees": Employee.query.filter_by(is_deleted=False, employment_status="Resigned").count(),
        "pending_returns": Employee.query.filter_by(is_deleted=False, employment_status="Resigned").all(),
    }
    stats["pending_return_count"] = sum(len(employee.current_assets) for employee in stats["pending_returns"])

    charts = {
        "by_status": chart_pairs(grouped_count(Asset.current_status)),
        "by_category": chart_pairs(db.session.query(AssetCategory.name, func.count(Asset.id)).join(Asset, Asset.category_id == AssetCategory.id).filter(Asset.is_deleted.is_(False)).group_by(AssetCategory.name).all()),
        "by_unit": chart_pairs(db.session.query(Unit.name, func.count(Asset.id)).join(Asset, Asset.current_unit_id == Unit.id).filter(Asset.is_deleted.is_(False)).group_by(Unit.name).all()),
        "by_location": chart_pairs(db.session.query(Location.name, func.count(Asset.id)).join(Asset, Asset.current_location_id == Location.id).filter(Asset.is_deleted.is_(False)).group_by(Location.name).all()),
        "by_department": chart_pairs(db.session.query(Department.name, func.count(Employee.id)).join(Employee, Department.id == Employee.department_id).group_by(Department.name).all()),
        "monthly_assignments": monthly_chart(monthly_count(AssetAssignment)),
        "monthly_returns": monthly_chart(monthly_count(AssetReturn)),
        "monthly_transfers": monthly_chart(monthly_count(AssetTransfer)),
    }
    recent = {
        "assignments": AssetAssignment.query.order_by(AssetAssignment.created_at.desc()).limit(5).all(),
        "returns": AssetReturn.query.order_by(AssetReturn.created_at.desc()).limit(5).all(),
        "transfers": AssetTransfer.query.order_by(AssetTransfer.created_at.desc()).limit(5).all(),
        "repairs": MaintenanceRecord.query.order_by(MaintenanceRecord.created_at.desc()).limit(5).all(),
    }
    recent["warranties"] = Asset.query.filter(Asset.is_deleted.is_(False),
        Asset.warranty_end_date.between(date.today(), date.today()+timedelta(days=30))).order_by(Asset.warranty_end_date).all()
    filters = request.args
    return render_template("dashboard/index.html", stats=stats, charts=charts, recent=recent, filters=filters, units=units)


@bp.route("/search")
@permission_required("dashboard.view")
def search():
    term = request.args.get("q", "").strip()
    assets = []
    employees = []
    if term:
        pattern = f"%{term}%"
        assets = (
            Asset.query.filter_by(is_deleted=False)
            .filter(
                (Asset.asset_id.ilike(pattern))
                | (Asset.asset_tag.ilike(pattern))
                | (Asset.serial_number.ilike(pattern))
                | Asset.current_unit.has(Unit.name.ilike(pattern))
                | Asset.current_location.has(Location.name.ilike(pattern))
                | Asset.ip_address.ilike(pattern)
                | (Asset.hostname.ilike(pattern))
                | (Asset.mac_address.ilike(pattern))
            )
            .limit(25)
            .all()
        )
        employees = (
            Employee.query.filter_by(is_deleted=False)
            .filter(
                (Employee.employee_id.ilike(pattern))
                | (Employee.full_name.ilike(pattern))
                | (Employee.email.ilike(pattern))
            )
            .limit(25)
            .all()
        )
    return render_template("dashboard/search.html", term=term, assets=assets, employees=employees)


def grouped_count(column):
    return db.session.query(column, func.count(Asset.id)).filter(Asset.is_deleted.is_(False)).group_by(column).all()


def monthly_count(model):
    year = date.today().year
    stamp = {AssetAssignment: AssetAssignment.assignment_date, AssetTransfer: AssetTransfer.transfer_date,
             AssetReturn: AssetReturn.return_date}[model]
    rows = (
        db.session.query(extract("month", stamp), func.count(model.id))
        .filter(extract("year", stamp) == year)
        .group_by(extract("month", stamp))
        .all()
    )
    counts = {int(month): count for month, count in rows}
    return [(month, counts.get(month, 0)) for month in range(1, 13)]


def chart_pairs(rows):
    labels = []
    values = []
    for label, count in rows:
        labels.append(label or "Unassigned")
        values.append(count)
    return {"labels": labels, "values": values}


def monthly_chart(rows):
    labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return {"labels": labels, "values": [count for _, count in rows]}
