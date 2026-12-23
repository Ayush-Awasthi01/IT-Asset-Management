from io import BytesIO

from openpyxl import Workbook, load_workbook
from app.extensions import db
from app.models import ASSET_STATUSES, Asset, AssetCategory, Company, Department, Employee, Location, Unit
from app.services.audit import log_action


TEMPLATES = {
    "employees": ["employee_id", "first_name", "last_name", "email", "department", "unit", "location", "designation"],
    "assets": ["asset_id", "asset_tag", "serial_number", "category", "brand", "model", "status", "unit", "location"],
    "locations": ["company", "unit", "name", "location_type", "office", "building", "floor", "seat", "city"],
    "departments": ["company", "unit", "name", "code"],
}


def template_workbook(kind):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = kind.title()
    sheet.append(TEMPLATES[kind])
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer


def _row_dict(headers, row):
    return {headers[index]: row[index] for index in range(len(headers))}


def _get_or_create(model, defaults=None, **lookup):
    obj = model.query.filter_by(**lookup).first()
    if obj:
        return obj
    obj = model(**lookup, **(defaults or {}))
    db.session.add(obj)
    db.session.flush()
    return obj


def import_workbook(kind, file_storage, actor=None):
    stream = getattr(file_storage, "stream", file_storage)
    from zipfile import ZipFile, BadZipFile
    from openpyxl.utils.exceptions import InvalidFileException
    from xml.etree.ElementTree import ParseError
    try:
        with ZipFile(stream) as archive:
            if sum(i.file_size for i in archive.infolist()) > 32 * 1024 * 1024:
                raise ValueError()
        workbook = load_workbook(stream, data_only=True, read_only=True, keep_links=False)
        if not workbook.active or not 0 < (workbook.active.max_row or 0) <= 10001 or not 0 < (workbook.active.max_column or 0) <= 50:
            raise ValueError()
        try:
            rows = list(workbook.active.iter_rows(values_only=True, max_row=workbook.active.max_row, max_col=workbook.active.max_column))
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError, ParseError):
        return {"successful": 0, "failed": 1, "duplicates": 0, "errors": ["Invalid workbook or size limit exceeded."]}

    if not rows:
        return {"successful": 0, "failed": 1, "duplicates": 0, "errors": ["Empty workbook."]}
    headers = [str(value).strip() for value in rows[0]]
    required = TEMPLATES[kind]
    missing = [field for field in required if field not in headers]
    if missing:
        return {"successful": 0, "failed": 1, "duplicates": 0, "errors": [f"Missing columns: {', '.join(missing)}"]}

    result = {"successful": 0, "failed": 0, "duplicates": 0, "errors": []}
    try:
        with db.session.begin_nested():
            for line_no, row in enumerate(rows[1:], start=2):
                if not any(row):
                    continue
                data = _row_dict(headers, row)
                try:
                    created = _import_row(kind, data)
                    if created:
                        result["successful"] += 1
                    else:
                        result["duplicates"] += 1
                except ValueError as exc:
                    result["failed"] += 1
                    result["errors"].append(f"Line {line_no}: {exc}")
            if result["failed"]:
                raise ValueError("Import contains validation errors.")
        log_action(f"{kind.title()} imported", "Import", kind, new_value=result, user=actor)
        db.session.commit()
    except ValueError:
        result["successful"] = 0
        db.session.rollback()
    return result


def _import_row(kind, data):
    if kind == "employees":
        return _import_employee(data)
    if kind == "assets":
        return _import_asset(data)
    if kind == "locations":
        return _import_location(data)
    if kind == "departments":
        return _import_department(data)
    raise ValueError("Unsupported import type.")


def _import_employee(data):
    employee_id = str(data.get("employee_id") or "").strip()
    email = str(data.get("email") or "").strip()
    if not employee_id or not email:
        raise ValueError("employee_id and email are required.")
    if Employee.query.filter((Employee.employee_id == employee_id) | (Employee.email == email)).first():
        return False
    unit = Unit.query.filter_by(name=data.get("unit")).first() if data.get("unit") else None
    location = Location.query.filter_by(name=data.get("location")).first() if data.get("location") else None
    department = Department.query.filter_by(name=data.get("department")).first() if data.get("department") else None
    employee = Employee(
        employee_id=employee_id,
        first_name=str(data.get("first_name") or "").strip(),
        last_name=str(data.get("last_name") or "").strip(),
        email=email,
        department=department,
        unit=unit,
        location=location,
        company=unit.company if unit else None,
        designation=data.get("designation"),
        employment_status="Active",
    )
    employee.mark_name()
    db.session.add(employee)
    return True


def _import_asset(data):
    serial = str(data.get("serial_number") or "").strip()
    asset_id = str(data.get("asset_id") or "").strip()
    tag = str(data.get("asset_tag") or "").strip()
    if not serial or not asset_id or not tag:
        raise ValueError("asset_id, asset_tag, and serial_number are required.")
    if Asset.query.filter(
        (Asset.asset_id == asset_id) | (Asset.asset_tag == tag) | (Asset.serial_number == serial)
    ).first():
        return False
    if data.get("status") and (data["status"] not in ASSET_STATUSES or data["status"] == "Assigned"):
        raise ValueError("Use a valid inventory status and assign through the custody workflow.")
    category_name = data.get("category") or "Other"
    category = _get_or_create(AssetCategory, name=category_name)
    unit = Unit.query.filter_by(name=data.get("unit")).first() if data.get("unit") else None
    location = Location.query.filter_by(name=data.get("location")).first() if data.get("location") else None
    db.session.add(
        Asset(
            asset_id=asset_id,
            asset_tag=tag,
            serial_number=serial,
            category=category,
            brand=data.get("brand"),
            model=data.get("model"),
            current_status=data.get("status") or "Available",
            current_unit=unit,
            current_location=location,
        )
    )
    return True


def _import_location(data):
    company = _get_or_create(Company, name=data.get("company") or "Default Company")
    unit = _get_or_create(Unit, company=company, name=data.get("unit") or "Default Unit")
    if Location.query.filter_by(unit=unit, name=data.get("name")).first():
        return False
    db.session.add(
        Location(
            unit=unit,
            name=data.get("name"),
            location_type=data.get("location_type") or "Office",
            office=data.get("office"),
            building=data.get("building"),
            floor=data.get("floor"),
            seat=data.get("seat"),
            city=data.get("city"),
        )
    )
    return True


def _import_department(data):
    company = _get_or_create(Company, name=data.get("company") or "Default Company")
    unit = Unit.query.filter_by(company=company, name=data.get("unit")).first() if data.get("unit") else None
    if Department.query.filter_by(company=company, name=data.get("name")).first():
        return False
    db.session.add(Department(company=company, unit=unit, name=data.get("name"), code=data.get("code")))
    return True
