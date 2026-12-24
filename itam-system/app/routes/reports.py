import csv
from io import StringIO, BytesIO
from flask import Blueprint, abort, request, render_template, send_file
from openpyxl import Workbook
from app.utils.decorators import permission_required
from app.forms import ReportFilterForm
from app.models import Asset, AssetAssignment, AssetTransfer, AssetReturn, MaintenanceRecord, AssetHistory, Employee
from app.routes.helpers import assign_report_choices
from app.services.reports import simple_pdf

bp = Blueprint("reports", __name__, url_prefix="/reports")
TRANSACTIONS = {
    "assignments": (AssetAssignment, "assignment_date"),
    "returns": (AssetReturn, "return_date"),
    "transfers": (AssetTransfer, "transfer_date"),
    "maintenance": (MaintenanceRecord, "reported_date"),
    "history": (AssetHistory, "event_date"),
}


def name(obj):
    return getattr(obj, "full_name", None) or getattr(obj, "name", "")


def dataset(limit=None):
    form = ReportFilterForm(request.args, meta={"csrf": False})
    assign_report_choices(form)
    kind = form.report_type.data or "assets"
    form.report_type.data = kind
    if not form.validate():
        abort(400)
    first, last = form.start_date.data, form.end_date.data
    if first and last and first > last:
        abort(400)
    staff = kind in {"employees", "pending_clearance"}
    event = kind in TRANSACTIONS
    if staff:
        q = Employee.query.filter_by(is_deleted=False)
        if kind == "pending_clearance":
            q = q.filter(Employee.employment_status.in_(["Resigned", "Terminated", "Retired", "Inactive"]),
                         Employee.assignments.any(AssetAssignment.active.is_(True)))
        if form.category_id.data:
            q = q.filter(Employee.assignments.any(AssetAssignment.active.is_(True) & AssetAssignment.asset.has(Asset.category_id == form.category_id.data)))
        columns = Employee.unit_id, Employee.location_id, Employee.department_id
        stamp = Employee.exit_date if kind == "pending_clearance" else Employee.joining_date
        state = Employee.employment_status
        headers = ["Employee ID", "Employee", "Department", "Unit", "Status", "Held", "Asset IDs"]
        def values(x):
            assets = [a.asset_id for a in x.current_assets if not a.is_deleted]
            return [x.employee_id, x.full_name, name(x.department), name(x.unit), x.employment_status, len(assets), ", ".join(assets)]
    else:
        if event:
            model, field = TRANSACTIONS[kind]
            stamp = getattr(model, field)
            q = model.query.join(Asset, model.asset_id == Asset.id)
            headers = ["Record", "Asset ID", "Date", "Employee", "Result", "Details"]
            def values(x):
                who = getattr(x, "employee", None) or getattr(x, "new_employee", None)
                if kind == "assignments":
                    result, details = ("Active" if x.active else "Closed"), x.accessories_summary
                elif kind == "returns":
                    result, details = x.condition, x.damage_description
                elif kind == "transfers":
                    result, details = name(x.new_unit), x.reason
                elif kind == "maintenance":
                    result, details = x.status, x.issue
                else:
                    result, details = x.event_type, x.title
                return [x.id, x.asset.asset_id, getattr(x, field), name(who), result, details]
        else:
            q = Asset.query.filter_by(is_deleted=False)
            stamp = Asset.purchase_date
            headers = ["Asset ID", "Tag", "Serial", "Category", "Status", "Employee", "Unit", "Location", "Warranty"]
            def values(x):
                return [x.asset_id, x.asset_tag, x.serial_number, name(x.category), x.current_status,
                        name(x.current_employee), name(x.current_unit), name(x.current_location), x.warranty_end_date]
        q = q.outerjoin(Employee, Employee.id == Asset.current_employee_id)
        columns = Asset.current_unit_id, Asset.current_location_id, Employee.department_id
        state = Asset.current_status
        if form.category_id.data:
            q = q.filter(Asset.category_id == form.category_id.data)
    status = {"assigned_assets":"Assigned", "available_assets":"Available",
              "repair_assets":"Under Repair", "retired_assets":"Retired"}.get(kind, form.status.data)
    if status:
        q = q.filter(state == status)
    for col, f in zip(columns, [form.unit_id, form.location_id, form.department_id]):
        if f.data:
            q = q.filter(col == f.data)
    if first:
        q = q.filter(stamp >= first)
    if last:
        q = q.filter(stamp <= last)
    q = q.order_by(stamp.desc().nullslast(), (model if event else Employee if staff else Asset).id)
    return form, kind, headers, [values(x) for x in q.limit(limit)]


@bp.get("/")
@permission_required("reports.view")
def index():
    form, kind, headers, rows = dataset(50)
    return render_template("reports/index.html", form=form, report_type=kind, headers=headers, preview=rows)


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@bp.get("/export/<format>")
@permission_required("reports.view")
def export(format):
    if format not in {"csv", "pdf", "xlsx"}:
        abort(404)
    _, kind, headers, rows = dataset()
    if format == "pdf":
        from app.models import SystemSetting
        from xml.sax.saxutils import escape
        brand = SystemSetting.query.filter_by(key="company_brand").first()
        prefix = escape(brand.value[:36])+" / " if brand else ""
        stream = simple_pdf(prefix+kind.replace("_", " ").title(), headers, rows)
    else:
        records = [headers] + [[safe(v) for v in row] for row in rows]
        if format == "csv":
            output = StringIO()
            csv.writer(output).writerows(records)
            stream = BytesIO(output.getvalue().encode("utf-8-sig"))
        else:
            book = Workbook()
            sheet = book.active
            sheet.title = kind
            sheet.freeze_panes = "B2"
            for row in records:
                sheet.append(row)
            sheet.auto_filter.ref = sheet.dimensions
            for col in sheet.columns:
                sheet.column_dimensions[col[0].column_letter].width = min(48, max(len(str(c.value)) for c in col) + 4)
            stream = BytesIO()
            book.save(stream)
            stream.seek(0)
    return send_file(stream, as_attachment=True, download_name=f"{kind}.{format}")
