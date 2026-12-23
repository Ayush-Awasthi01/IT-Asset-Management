import csv
from io import BytesIO, StringIO

from openpyxl import Workbook
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.models import Asset, AssetAssignment, AssetReturn, AssetTransfer, Employee, MaintenanceRecord


def asset_rows(filters=None):
    query = Asset.query.filter_by(is_deleted=False)
    filters = filters or {}
    if filters.get("status"):
        query = query.filter_by(current_status=filters["status"])
    if filters.get("category_id"):
        query = query.filter_by(category_id=filters["category_id"])
    if filters.get("unit_id"):
        query = query.filter_by(current_unit_id=filters["unit_id"])
    return query.order_by(Asset.asset_id).all()


def employee_rows(filters=None):
    query = Employee.query.filter_by(is_deleted=False)
    filters = filters or {}
    if filters.get("status"):
        query = query.filter_by(employment_status=filters["status"])
    if filters.get("department_id"):
        query = query.filter_by(department_id=filters["department_id"])
    if filters.get("unit_id"):
        query = query.filter_by(unit_id=filters["unit_id"])
    return query.order_by(Employee.full_name).all()


def transaction_rows(kind):
    models = {
        "assignments": AssetAssignment,
        "returns": AssetReturn,
        "transfers": AssetTransfer,
        "maintenance": MaintenanceRecord,
    }
    model = models[kind]
    return model.query.order_by(model.created_at.desc()).all()


def assets_excel(filters=None):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Assets"
    headers = [
        "Asset ID",
        "Tag",
        "Serial",
        "Category",
        "Brand",
        "Model",
        "Status",
        "Employee",
        "Unit",
        "Location",
        "Warranty End",
    ]
    sheet.append(headers)
    for asset in asset_rows(filters):
        sheet.append(
            [
                asset.asset_id,
                asset.asset_tag,
                asset.serial_number,
                asset.category.name if asset.category else "",
                asset.brand,
                asset.model,
                asset.current_status,
                asset.current_employee.full_name if asset.current_employee else "",
                asset.current_unit.name if asset.current_unit else "",
                asset.current_location.display_name() if asset.current_location else "",
                asset.warranty_end_date,
            ]
        )
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer


def employees_excel(filters=None):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Employees"
    sheet.append(["Employee ID", "Name", "Email", "Department", "Unit", "Location", "Status", "Pending Assets"])
    for employee in employee_rows(filters):
        sheet.append(
            [
                employee.employee_id,
                employee.full_name,
                employee.email,
                employee.department.name if employee.department else "",
                employee.unit.name if employee.unit else "",
                employee.location.display_name() if employee.location else "",
                employee.employment_status,
                len(employee.current_assets),
            ]
        )
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer


def simple_pdf(title, headers, rows):
    buffer = BytesIO()
    from xml.sax.saxutils import escape
    from reportlab.platypus import SimpleDocTemplate, Paragraph, LongTable, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import landscape
    from reportlab.lib import colors
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), leftMargin=28, rightMargin=28)
    styles = getSampleStyleSheet()
    cells = [[Paragraph(escape(str(v if v is not None else "")), styles["BodyText"]) for v in row] for row in [headers]+list(rows)]
    table = LongTable(cells, colWidths=[doc.width/len(headers)]*len(headers), repeatRows=1, splitInRow=1)
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#cde7ff")),
                              ("VALIGN",(0,0),(-1,-1),"TOP"),("GRID",(0,0),(-1,-1),0.3,colors.lightgrey)]))
    doc.build([Paragraph(title, styles["Title"]), table])
    buffer.seek(0)
    return buffer


def assets_pdf(filters=None):
    rows = [
        [
            asset.asset_id,
            asset.asset_tag,
            asset.serial_number,
            asset.current_status,
            asset.current_employee.full_name if asset.current_employee else "",
        ]
        for asset in asset_rows(filters)
    ]
    return simple_pdf("Asset Report", ["Asset", "Tag", "Serial", "Status", "Employee"], rows)


def employee_clearance_pdf(employee):
    rows = [
        [asset.asset_id, asset.asset_tag, asset.serial_number, asset.current_status]
        for asset in employee.current_assets
    ]
    if not rows:
        rows = [["No pending assets", "", "", "Completed"]]
    return simple_pdf(
        f"Asset Clearance - {employee.full_name}",
        ["Asset", "Tag", "Serial", "Status"],
        rows,
    )


def assets_csv(filters=None):
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow(["asset_id", "asset_tag", "serial_number", "status", "employee"])
    for asset in asset_rows(filters):
        writer.writerow(
            [
                asset.asset_id,
                asset.asset_tag,
                asset.serial_number,
                asset.current_status,
                asset.current_employee.full_name if asset.current_employee else "",
            ]
        )
    return stream.getvalue()
