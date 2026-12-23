from flask import flash

from app.models import Asset, AssetCategory, Company, Department, Employee, Location, Role, Unit, User


def _blank(label="Any"):
    return [('', label)]


def _choices(items, label_func=str, blank_label=None):
    rows = _blank(blank_label) if blank_label else []
    rows.extend((item.id, label_func(item)) for item in items)
    return rows


def active_companies():
    return Company.query.filter_by(is_deleted=False).order_by(Company.name).all()


def active_units():
    return Unit.query.filter_by(is_deleted=False).order_by(Unit.name).all()


def active_locations():
    return Location.query.filter_by(is_deleted=False).order_by(Location.name).all()


def active_departments():
    return Department.query.filter_by(is_deleted=False).order_by(Department.name).all()


def active_categories():
    return AssetCategory.query.filter_by(is_deleted=False).order_by(AssetCategory.name).all()


def active_employees():
    return Employee.query.filter_by(is_deleted=False).order_by(Employee.full_name).all()


def active_users():
    return User.query.filter_by(active=True).order_by(User.full_name).all()


def assign_employee_choices(form, include_blank=True):
    form.department_id.choices = _choices(active_departments(), blank_label="Select department" if include_blank else None)
    form.manager_id.choices = _choices(active_employees(), lambda employee: employee.full_name, blank_label="No manager")
    form.company_id.choices = _choices(active_companies(), blank_label="Select company")
    form.unit_id.choices = _choices(active_units(), blank_label="Select unit")
    form.location_id.choices = _choices(active_locations(), lambda location: location.display_name(), blank_label="Select location")


def assign_asset_choices(form):
    form.category_id.choices = _choices(active_categories())
    form.current_unit_id.choices = _choices(active_units(), blank_label="Select unit")
    form.current_location_id.choices = _choices(active_locations(), lambda location: location.display_name(), blank_label="Select location")


def assign_assignment_choices(form):
    available_assets = Asset.query.filter_by(is_deleted=False, current_status="Available").order_by(Asset.asset_id).all()
    form.asset_id.choices = _choices(available_assets, lambda asset: f"{asset.asset_id} - {asset.serial_number}")
    form.employee_id.choices = _choices(
        Employee.query.filter_by(is_deleted=False).filter(Employee.employment_status.in_(["Active", "On Leave", "Transferred"])).order_by(Employee.full_name).all(),
        lambda employee: f"{employee.full_name} ({employee.employee_id})",
    )
    form.company_id.choices = _choices(active_companies(), blank_label="Use employee company")
    form.unit_id.choices = _choices(active_units(), blank_label="Use employee unit")
    form.location_id.choices = _choices(active_locations(), lambda location: location.display_name(), blank_label="Use employee location")


def assign_return_choices(form):
    assigned_assets = Asset.query.filter_by(is_deleted=False, current_status="Assigned").order_by(Asset.asset_id).all()
    form.asset_id.choices = _choices(assigned_assets, lambda asset: f"{asset.asset_id} - {asset.current_employee.full_name if asset.current_employee else 'Assigned'}")
    form.employee_id.choices = _choices(active_employees(), lambda employee: f"{employee.full_name} ({employee.employee_id})")


def assign_transfer_choices(form):
    form.asset_id.choices = _choices(Asset.query.filter_by(is_deleted=False).order_by(Asset.asset_id).all(), lambda asset: f"{asset.asset_id} - {asset.current_status}")
    form.new_employee_id.choices = _choices(active_employees(), lambda employee: f"{employee.full_name} ({employee.employee_id})", blank_label="No employee change")
    form.new_unit_id.choices = _choices(active_units(), blank_label="No unit change")
    form.new_location_id.choices = _choices(active_locations(), lambda location: location.display_name(), blank_label="No location change")
    form.approved_by_id.choices = _choices(active_users(), lambda user: user.full_name, blank_label="Not approved")


def assign_employee_transfer_choices(form):
    form.new_department_id.choices = _choices(active_departments(), blank_label="No department change")
    form.new_unit_id.choices = _choices(active_units(), blank_label="No unit change")
    form.new_location_id.choices = _choices(active_locations(), lambda location: location.display_name(), blank_label="No location change")


def assign_maintenance_choices(form):
    form.asset_id.choices = _choices(Asset.query.filter_by(is_deleted=False).order_by(Asset.asset_id).all(), lambda asset: f"{asset.asset_id} - {asset.current_status}")


def assign_report_choices(form):
    form.unit_id.choices = _choices(active_units(), blank_label="All units")
    form.location_id.choices = _choices(active_locations(), lambda location: location.display_name(), blank_label="All locations")
    form.department_id.choices = _choices(active_departments(), blank_label="All departments")
    form.category_id.choices = _choices(active_categories(), blank_label="All categories")


def assign_accessory_choices(form):
    form.current_employee_id.choices = _choices(active_employees(), lambda employee: f"{employee.full_name} ({employee.employee_id})", blank_label="Not assigned")
    form.current_asset_id.choices = _choices(Asset.query.filter_by(is_deleted=False).order_by(Asset.asset_id).all(), lambda asset: asset.asset_id, blank_label="No linked asset")


def flash_form_errors(form):
    for field, errors in form.errors.items():
        label = getattr(form, field).label.text if hasattr(form, field) else field
        for error in errors:
            flash(f"{label}: {error}", "danger")


def role_choices():
    return [(role.id, role.name) for role in Role.query.order_by(Role.name).all()]
