from datetime import date

from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    HiddenField,
    PasswordField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, ValidationError

from app.models import ASSET_STATUSES, EMPLOYEE_STATUSES, RETURN_CONDITIONS


def nullable_int(value):
    if value in (None, "", "None"):
        return None
    return int(value)


def date_not_inverted(form, field):
    start = getattr(form, "warranty_start_date", None)
    if start and start.data and field.data and field.data < start.data:
        raise ValidationError("End date must be after start date.")


class BaseForm(FlaskForm):
    submit = SubmitField("Save")


class LoginForm(FlaskForm):
    username = StringField("Username or email", validators=[DataRequired(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=256)])
    remember = BooleanField("Remember me")
    submit = SubmitField("Sign in")


class UserForm(BaseForm):
    unit_id = SelectField("Managed unit (Unit Manager)", coerce=nullable_int, validators=[Optional()])
    username = StringField("Username", validators=[DataRequired(), Length(max=80)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=160)])
    role_id = SelectField("Role", coerce=int, validators=[DataRequired()])
    password = PasswordField("Password", validators=[Optional(), Length(min=8, max=128)])
    confirm_password = PasswordField("Confirm password", validators=[EqualTo("password")])
    active = BooleanField("Active", default=True)


class RoleForm(BaseForm):
    name = StringField("Role name", validators=[DataRequired(), Length(max=80)])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    permissions = SelectMultipleField("Permissions", coerce=int)


class CompanyForm(BaseForm):
    name = StringField("Company name", validators=[DataRequired(), Length(max=160)])
    legal_name = StringField("Legal name", validators=[Optional(), Length(max=220)])
    notes = TextAreaField("Notes", validators=[Optional()])


class UnitForm(BaseForm):
    company_id = SelectField("Company", coerce=int, validators=[DataRequired()])
    name = StringField("Unit name", validators=[DataRequired(), Length(max=160)])
    code = StringField("Code", validators=[Optional(), Length(max=40)])
    notes = TextAreaField("Notes", validators=[Optional()])


class LocationForm(BaseForm):
    unit_id = SelectField("Unit", coerce=int, validators=[DataRequired()])
    parent_id = SelectField("Parent", coerce=nullable_int, validators=[Optional()])
    name = StringField("Name", validators=[DataRequired(), Length(max=180)])
    location_type = SelectField(
        "Type",
        choices=[("Office", "Office"), ("Plant", "Plant"), ("Building", "Building"), ("Floor", "Floor"), ("Seat", "Seat")],
        validators=[DataRequired()],
    )
    office = StringField("Office / plant", validators=[Optional(), Length(max=180)])
    building = StringField("Building", validators=[Optional(), Length(max=180)])
    floor = StringField("Floor", validators=[Optional(), Length(max=60)])
    seat = StringField("Seat / cabin", validators=[Optional(), Length(max=80)])
    city = StringField("City", validators=[Optional(), Length(max=120)])
    state = StringField("State", validators=[Optional(), Length(max=120)])
    country = StringField("Country", validators=[Optional(), Length(max=120)])
    notes = TextAreaField("Notes", validators=[Optional()])


class DepartmentForm(BaseForm):
    company_id = SelectField("Company", coerce=nullable_int, validators=[Optional()])
    unit_id = SelectField("Unit", coerce=nullable_int, validators=[Optional()])
    name = StringField("Department name", validators=[DataRequired(), Length(max=160)])
    code = StringField("Code", validators=[Optional(), Length(max=40)])


class AssetCategoryForm(BaseForm):
    name = StringField("Category name", validators=[DataRequired(), Length(max=140)])
    description = TextAreaField("Description", validators=[Optional()])


class AccessoryForm(BaseForm):
    accessory_id = StringField("Accessory ID", validators=[DataRequired(), Length(max=80)])
    category = StringField("Category", validators=[DataRequired(), Length(max=120)])
    serial_number = StringField("Serial number", validators=[Optional(), Length(max=140)])
    brand = StringField("Brand", validators=[Optional(), Length(max=120)])
    model = StringField("Model", validators=[Optional(), Length(max=160)])
    status = SelectField(
        "Status",
        choices=[
            ("Available", "Available"),
            ("Assigned", "Assigned"),
            ("Under Repair", "Under Repair"),
            ("Lost", "Lost"),
            ("Retired", "Retired"),
        ],
    )
    current_employee_id = SelectField("Current employee", coerce=nullable_int, validators=[Optional()])
    current_asset_id = SelectField("Current asset", coerce=nullable_int, validators=[Optional()])
    purchase_date = DateField("Purchase date", validators=[Optional()])
    condition = SelectField("Condition", choices=[("Excellent", "Excellent"), ("Good", "Good"), ("Fair", "Fair"), ("Damaged", "Damaged")])


class EmployeeForm(BaseForm):
    employee_id = StringField("Employee ID", validators=[DataRequired(), Length(max=80)])
    first_name = StringField("First name", validators=[DataRequired(), Length(max=90)])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=90)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Phone", validators=[Optional(), Length(max=40)])
    employee_type = SelectField(
        "Employee type",
        choices=[("Full Time", "Full Time"), ("Contractor", "Contractor"), ("Intern", "Intern"), ("Consultant", "Consultant")],
    )
    department_id = SelectField("Department", coerce=nullable_int, validators=[Optional()])
    designation = StringField("Designation", validators=[Optional(), Length(max=120)])
    manager_id = SelectField("Manager", coerce=nullable_int, validators=[Optional()])
    company_id = SelectField("Company", coerce=nullable_int, validators=[Optional()])
    unit_id = SelectField("Unit", coerce=nullable_int, validators=[Optional()])
    location_id = SelectField("Location", coerce=nullable_int, validators=[Optional()])
    floor = StringField("Floor", validators=[Optional(), Length(max=60)])
    seat = StringField("Seat / cabin", validators=[Optional(), Length(max=80)])
    joining_date = DateField("Joining date", default=date.today, validators=[Optional()])
    exit_date = DateField("Exit date", validators=[Optional()])
    employment_status = SelectField("Status", choices=[(status, status) for status in EMPLOYEE_STATUSES])
    exit_reason = StringField("Exit reason", validators=[Optional(), Length(max=255)])
    notes = TextAreaField("Notes", validators=[Optional()])
    profile_photo = FileField("Profile photo", validators=[Optional()])


class AssetForm(BaseForm):
    asset_id = StringField("Asset ID", validators=[DataRequired(), Length(max=80)])
    asset_tag = StringField("Asset tag", validators=[DataRequired(), Length(max=80)])
    serial_number = StringField("Serial number", validators=[DataRequired(), Length(max=140)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    asset_type = StringField("Asset type", validators=[Optional(), Length(max=120)])
    brand = StringField("Brand", validators=[Optional(), Length(max=120)])
    model = StringField("Model", validators=[Optional(), Length(max=160)])
    manufacturer = StringField("Manufacturer", validators=[Optional(), Length(max=160)])
    processor = StringField("Processor", validators=[Optional(), Length(max=160)])
    ram = StringField("RAM", validators=[Optional(), Length(max=80)])
    storage = StringField("Storage", validators=[Optional(), Length(max=120)])
    operating_system = StringField("Operating system", validators=[Optional(), Length(max=160)])
    mac_address = StringField("MAC address", validators=[Optional(), Length(max=80)])
    hostname = StringField("Hostname", validators=[Optional(), Length(max=160)])
    ip_address = StringField("IP address", validators=[Optional(), Length(max=45)])

    def validate_ip_address(self, field):
        from app.network import normalize_ip
        try:
            field.data = normalize_ip(field.data)
        except ValueError:
            raise ValidationError("Enter a valid IPv4 or IPv6 address.")
    purchase_date = DateField("Purchase date", validators=[Optional()])
    purchase_price = DecimalField("Purchase price", validators=[Optional()], places=2)
    vendor = StringField("Vendor", validators=[Optional(), Length(max=160)])
    invoice_number = StringField("Invoice number", validators=[Optional(), Length(max=140)])
    warranty_start_date = DateField("Warranty start", validators=[Optional()])
    warranty_end_date = DateField("Warranty end", validators=[Optional(), date_not_inverted])
    current_status = SelectField("Status", choices=[(status, status) for status in ASSET_STATUSES])
    current_unit_id = SelectField("Unit", coerce=nullable_int, validators=[Optional()])
    current_location_id = SelectField("Location", coerce=nullable_int, validators=[Optional()])
    notes = TextAreaField("Notes", validators=[Optional()])


class AssignmentForm(FlaskForm):
    asset_id = SelectField("Asset", coerce=int, validators=[DataRequired()])
    employee_id = SelectField("Employee", coerce=int, validators=[DataRequired()])
    company_id = SelectField("Company", coerce=nullable_int, validators=[Optional()])
    unit_id = SelectField("Unit", coerce=nullable_int, validators=[Optional()])
    location_id = SelectField("Location", coerce=nullable_int, validators=[Optional()])
    assignment_date = DateField("Assignment date", default=date.today, validators=[DataRequired()])
    expected_return_date = DateField("Expected return", validators=[Optional()])
    accessories_summary = TextAreaField("Accessories", validators=[Optional()])
    remarks = TextAreaField("Remarks", validators=[Optional()])
    submit = SubmitField("Confirm assignment")


class ReturnForm(FlaskForm):
    asset_id = SelectField("Asset", coerce=int, validators=[DataRequired()])
    employee_id = SelectField("Employee", coerce=int, validators=[DataRequired()])
    return_date = DateField("Return date", default=date.today, validators=[DataRequired()])
    condition = SelectField("Condition", choices=[(condition, condition) for condition in RETURN_CONDITIONS])
    damage_description = TextAreaField("Damage description", validators=[Optional()])
    charger_returned = BooleanField("Charger")
    bag_returned = BooleanField("Bag")
    mouse_returned = BooleanField("Mouse")
    keyboard_returned = BooleanField("Keyboard")
    other_accessories = TextAreaField("Other accessories", validators=[Optional()])
    photos = FileField("Photos", validators=[Optional()])
    remarks = TextAreaField("Remarks", validators=[Optional()])
    submit = SubmitField("Record return")


class TransferForm(FlaskForm):
    asset_id = SelectField("Asset", coerce=int, validators=[DataRequired()])
    new_employee_id = SelectField("New employee", coerce=nullable_int, validators=[Optional()])
    new_unit_id = SelectField("New unit", coerce=nullable_int, validators=[Optional()])
    new_location_id = SelectField("New location", coerce=nullable_int, validators=[Optional()])
    transfer_date = DateField("Transfer date", default=date.today, validators=[DataRequired()])
    reason = StringField("Reason", validators=[DataRequired(), Length(max=255)])
    approved_by_id = SelectField("Approved by", coerce=nullable_int, validators=[Optional()])
    remarks = TextAreaField("Remarks", validators=[Optional()])
    submit = SubmitField("Record transfer")


class EmployeeTransferForm(FlaskForm):
    new_department_id = SelectField("New department", coerce=nullable_int, validators=[Optional()])
    new_designation = StringField("New designation", validators=[Optional(), Length(max=120)])
    new_unit_id = SelectField("New unit", coerce=nullable_int, validators=[Optional()])
    new_location_id = SelectField("New location", coerce=nullable_int, validators=[Optional()])
    transfer_date = DateField("Transfer date", default=date.today, validators=[DataRequired()])
    assets_move_with_employee = BooleanField("Move assigned assets", default=True)
    remarks = TextAreaField("Remarks", validators=[Optional()])
    submit = SubmitField("Record employee transfer")


class ResignationForm(FlaskForm):
    exit_date = DateField("Exit date", default=date.today, validators=[DataRequired()])
    exit_reason = StringField("Reason", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Mark resigned")


class MaintenanceForm(FlaskForm):
    asset_id = SelectField("Asset", coerce=int, validators=[DataRequired()])
    issue = TextAreaField("Issue", validators=[DataRequired()])
    reported_date = DateField("Reported date", default=date.today, validators=[DataRequired()])
    sent_to_vendor = BooleanField("Sent to vendor")
    vendor = StringField("Vendor", validators=[Optional(), Length(max=160)])
    repair_start = DateField("Repair start", validators=[Optional()])
    repair_cost = DecimalField("Repair cost", validators=[Optional()], places=2)
    warranty_claim = BooleanField("Warranty claim")
    engineer = StringField("Engineer", validators=[Optional(), Length(max=160)])
    remarks = TextAreaField("Remarks", validators=[Optional()])
    submit = SubmitField("Start repair")


class MaintenanceCompleteForm(FlaskForm):
    resolution = TextAreaField("Resolution", validators=[DataRequired()])
    repair_end = DateField("Repair end", default=date.today, validators=[DataRequired()])
    repair_cost = DecimalField("Final cost", validators=[Optional()], places=2)
    submit = SubmitField("Complete repair")


class ReportFilterForm(FlaskForm):
    report_type = SelectField(
        "Report",
        choices=[
            ("assets", "All Assets"),
            ("history", "Asset history"),
            ("assigned_assets", "Assigned Assets"),
            ("available_assets", "Available Assets"),
            ("repair_assets", "Repair Assets"),
            ("retired_assets", "Retired Assets"),
            ("employees", "Employee Asset Report"),
            ("pending_clearance", "Pending Clearance"),
            ("assignments", "Assignment Report"),
            ("returns", "Return Report"),
            ("transfers", "Transfer Report"),
            ("maintenance", "Maintenance Report"),
        ],
    )
    unit_id = SelectField("Unit", coerce=nullable_int, validators=[Optional()])
    location_id = SelectField("Location", coerce=nullable_int, validators=[Optional()])
    department_id = SelectField("Department", coerce=nullable_int, validators=[Optional()])
    category_id = SelectField("Category", coerce=nullable_int, validators=[Optional()])
    status = StringField("Status", validators=[Optional(), Length(max=80)])
    start_date = DateField("From", validators=[Optional()])
    end_date = DateField("To", validators=[Optional()])
    submit = SubmitField("Apply")


class ImportForm(FlaskForm):
    kind = SelectField(
        "Import type",
        choices=[("employees", "Employees"), ("assets", "Assets"), ("locations", "Locations"), ("departments", "Departments")],
    )
    file = FileField("Excel file", validators=[DataRequired()])
    submit = SubmitField("Import")


class SettingForm(BaseForm):
    key = StringField("Key", validators=[DataRequired(), Length(max=120)])
    value = TextAreaField("Value", validators=[Optional()])
    description = StringField("Description", validators=[Optional(), Length(max=255)])


class DeleteForm(FlaskForm):
    id = HiddenField("ID", validators=[DataRequired()])
    submit = SubmitField("Confirm")
