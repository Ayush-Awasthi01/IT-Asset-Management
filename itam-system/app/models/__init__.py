from datetime import date, datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db

ASSET_STATUSES = [
    "Available",
    "Assigned",
    "Reserved",
    "Under Repair",
    "Lost",
    "Damaged",
    "Retired",
    "Disposed",
    "In Transit",
]

EMPLOYEE_STATUSES = [
    "Active",
    "On Leave",
    "Transferred",
    "Resigned",
    "Terminated",
    "Retired",
    "Inactive",
]

RETURN_CONDITIONS = ["Excellent", "Good", "Fair", "Damaged", "Requires Repair"]
MAINTENANCE_STATUSES = ["Open", "Completed", "Cancelled"]

role_permissions = db.Table(
    "role_permissions",
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id"), primary_key=True),
    db.Column(
        "permission_id", db.Integer, db.ForeignKey("permissions.id"), primary_key=True
    ),
)


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )


class SoftDeleteMixin:
    is_deleted = db.Column(db.Boolean, default=False, nullable=False, index=True)


class Permission(db.Model):
    __tablename__ = "permissions"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False, index=True)
    label = db.Column(db.String(160), nullable=False)

    def __repr__(self):
        return f"<Permission {self.name}>"


class Role(db.Model, TimestampMixin):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255))
    permissions = db.relationship(
        "Permission",
        secondary=role_permissions,
        lazy="subquery",
        backref=db.backref("roles", lazy=True),
    )

    def has_permission(self, permission_name):
        if self.name == "Super Admin":
            return True
        return any(permission.name == permission_name for permission in self.permissions)

    def __repr__(self):
        return f"<Role {self.name}>"


class Document(db.Model):
    __tablename__ = "documents"
    path = db.Column(db.String(255), primary_key=True)
    content = db.Column(db.LargeBinary, nullable=False)


class User(db.Model, UserMixin, TimestampMixin):
    session_key = db.Column(db.String(64))

    def revoke_sessions(self):
        from secrets import token_hex
        self.session_key = token_hex(32)

    def get_id(self):
        return f"{self.id}:{self.session_key}"
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    must_change_password = db.Column(db.Boolean, default=False, nullable=False)
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(160), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    role = db.relationship("Role", backref="users")

    @property
    def is_active(self):
        return self.active

    def set_password(self, password):
        self.revoke_sessions()
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def has_permission(self, permission_name):
        if self.role and self.role.name == "Employee":
            return False
        if self.role and self.role.name == "Unit Manager" and permission_name not in {"assets.view","employees.view","reports.view","dashboard.view"}:
            return False
        return self.role.has_permission(permission_name) if self.role else False

    def __repr__(self):
        return f"<User {self.username}>"


class Company(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "companies"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), unique=True, nullable=False, index=True)
    legal_name = db.Column(db.String(220))
    notes = db.Column(db.Text)
    units = db.relationship("Unit", back_populates="company")

    def __repr__(self):
        return self.name


class Unit(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "units"

    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"), nullable=False)
    name = db.Column(db.String(160), nullable=False, index=True)
    code = db.Column(db.String(40), index=True)
    notes = db.Column(db.Text)
    company = db.relationship("Company", back_populates="units")
    locations = db.relationship("Location", back_populates="unit")

    __table_args__ = (db.UniqueConstraint("company_id", "name", name="uq_unit_company"),)

    def __repr__(self):
        return self.name


class Location(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "locations"

    id = db.Column(db.Integer, primary_key=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    name = db.Column(db.String(180), nullable=False, index=True)
    location_type = db.Column(db.String(60), nullable=False, default="Office")
    office = db.Column(db.String(180))
    building = db.Column(db.String(180))
    floor = db.Column(db.String(60))
    seat = db.Column(db.String(80))
    city = db.Column(db.String(120), index=True)
    state = db.Column(db.String(120))
    country = db.Column(db.String(120), default="India")
    notes = db.Column(db.Text)
    unit = db.relationship("Unit", back_populates="locations")
    parent = db.relationship("Location", remote_side=[id], backref="children")

    def display_name(self):
        pieces = [self.name, self.building, self.floor, self.seat]
        return " / ".join(piece for piece in pieces if piece)

    def __repr__(self):
        return self.display_name()


class Department(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"))
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    name = db.Column(db.String(160), nullable=False, index=True)
    code = db.Column(db.String(40), index=True)
    company = db.relationship("Company")
    unit = db.relationship("Unit")

    __table_args__ = (db.UniqueConstraint("company_id", "name", name="uq_department_company"),)

    def __repr__(self):
        return self.name


class Employee(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "employees"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(80), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(180), nullable=False, index=True)
    first_name = db.Column(db.String(90), nullable=False)
    last_name = db.Column(db.String(90), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(40))
    employee_type = db.Column(db.String(80), default="Full Time")
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"))
    designation = db.Column(db.String(120))
    manager_id = db.Column(db.Integer, db.ForeignKey("employees.id"))
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"))
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), index=True)
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id"), index=True)
    floor = db.Column(db.String(60))
    seat = db.Column(db.String(80))
    joining_date = db.Column(db.Date)
    exit_date = db.Column(db.Date)
    employment_status = db.Column(db.String(40), nullable=False, default="Active", index=True)
    exit_reason = db.Column(db.String(255))
    notes = db.Column(db.Text)
    profile_photo = db.Column(db.String(255))

    department = db.relationship("Department")
    manager = db.relationship("Employee", remote_side=[id], backref="direct_reports")
    company = db.relationship("Company")
    unit = db.relationship("Unit")
    location = db.relationship("Location")
    assignments = db.relationship("AssetAssignment", back_populates="employee")

    __table_args__ = (
        db.Index("ix_employee_name_status", "full_name", "employment_status"),
    )

    @property
    def clearance_status(self):
        return "Completed" if not self.current_assets else "Pending"

    @property
    def current_assets(self):
        return [
            assignment.asset
            for assignment in self.assignments
            if assignment.active and assignment.asset and not assignment.asset.is_deleted
        ]

    def mark_name(self):
        self.full_name = f"{self.first_name} {self.last_name}".strip()

    def __repr__(self):
        return f"{self.full_name} ({self.employee_id})"


class AssetCategory(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "asset_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), unique=True, nullable=False, index=True)
    description = db.Column(db.Text)

    def __repr__(self):
        return self.name


class Asset(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "assets"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.String(80), unique=True, nullable=False, index=True)
    asset_tag = db.Column(db.String(80), unique=True, nullable=False, index=True)
    serial_number = db.Column(db.String(140), unique=True, nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("asset_categories.id"), nullable=False)
    asset_type = db.Column(db.String(120))
    brand = db.Column(db.String(120))
    model = db.Column(db.String(160))
    manufacturer = db.Column(db.String(160))
    processor = db.Column(db.String(160))
    ram = db.Column(db.String(80))
    storage = db.Column(db.String(120))
    operating_system = db.Column(db.String(160))
    mac_address = db.Column(db.String(80), index=True)
    hostname = db.Column(db.String(160), index=True)
    ip_address = db.Column(db.String(80))
    purchase_date = db.Column(db.Date)
    purchase_price = db.Column(db.Numeric(12, 2))
    vendor = db.Column(db.String(160))
    invoice_number = db.Column(db.String(140))
    warranty_start_date = db.Column(db.Date)
    warranty_end_date = db.Column(db.Date, index=True)
    current_status = db.Column(db.String(40), nullable=False, default="Available", index=True)
    current_employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), index=True)
    current_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), index=True)
    current_location_id = db.Column(db.Integer, db.ForeignKey("locations.id"), index=True)
    notes = db.Column(db.Text)
    qr_code_path = db.Column(db.String(255))

    category = db.relationship("AssetCategory")
    current_employee = db.relationship("Employee", foreign_keys=[current_employee_id])
    current_unit = db.relationship("Unit")
    current_location = db.relationship("Location")
    assignments = db.relationship(
        "AssetAssignment", back_populates="asset", order_by="AssetAssignment.assignment_date"
    )
    returns = db.relationship("AssetReturn", back_populates="asset")
    transfers = db.relationship("AssetTransfer", back_populates="asset")
    maintenance_records = db.relationship("MaintenanceRecord", back_populates="asset")
    history_entries = db.relationship(
        "AssetHistory", back_populates="asset", order_by="(AssetHistory.event_date, AssetHistory.id)"
    )
    accessories = db.relationship("Accessory", back_populates="current_asset")

    __table_args__ = (
        db.Index("ix_asset_identity_status", "asset_id", "asset_tag", "current_status"),
    )

    @property
    def active_assignment(self):
        return next((assignment for assignment in self.assignments if assignment.active), None)

    def __repr__(self):
        return f"{self.asset_id} - {self.serial_number}"


class Accessory(db.Model, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "accessories"

    id = db.Column(db.Integer, primary_key=True)
    accessory_id = db.Column(db.String(80), unique=True, nullable=False, index=True)
    category = db.Column(db.String(120), nullable=False, index=True)
    serial_number = db.Column(db.String(140), unique=True)
    brand = db.Column(db.String(120))
    model = db.Column(db.String(160))
    status = db.Column(db.String(40), default="Available", index=True)
    current_employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"))
    current_asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"))
    purchase_date = db.Column(db.Date)
    condition = db.Column(db.String(80), default="Good")
    current_employee = db.relationship("Employee")
    current_asset = db.relationship("Asset", back_populates="accessories")


class AssetAssignment(db.Model, TimestampMixin):
    __table_args__ = (db.Index("uq_open_assignment", "asset_id", unique=True,
                             sqlite_where=db.text("active"), postgresql_where=db.text("active")),)
    __tablename__ = "asset_assignments"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False, index=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id"))
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    assignment_date = db.Column(db.Date, nullable=False, default=date.today)
    expected_return_date = db.Column(db.Date)
    returned_at = db.Column(db.Date)
    accessories_summary = db.Column(db.Text)
    remarks = db.Column(db.Text)
    acknowledgment_path = db.Column(db.String(255))
    active = db.Column(db.Boolean, default=True, nullable=False, index=True)

    asset = db.relationship("Asset", back_populates="assignments")
    employee = db.relationship("Employee", back_populates="assignments")
    company = db.relationship("Company")
    unit = db.relationship("Unit")
    location = db.relationship("Location")
    assigned_by = db.relationship("User")


class AssetReturn(db.Model, TimestampMixin):
    __tablename__ = "asset_returns"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    assignment_id = db.Column(db.Integer, db.ForeignKey("asset_assignments.id"))
    return_date = db.Column(db.Date, nullable=False, default=date.today)
    returned_to_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    condition = db.Column(db.String(40), nullable=False)
    damage_description = db.Column(db.Text)
    charger_returned = db.Column(db.Boolean, default=False)
    bag_returned = db.Column(db.Boolean, default=False)
    mouse_returned = db.Column(db.Boolean, default=False)
    keyboard_returned = db.Column(db.Boolean, default=False)
    other_accessories = db.Column(db.Text)
    photos_path = db.Column(db.String(255))
    remarks = db.Column(db.Text)

    asset = db.relationship("Asset", back_populates="returns")
    employee = db.relationship("Employee")
    assignment = db.relationship("AssetAssignment")
    returned_to = db.relationship("User")


class AssetTransfer(db.Model, TimestampMixin):
    __tablename__ = "asset_transfers"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    previous_employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"))
    new_employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"))
    previous_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    new_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    previous_location_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    new_location_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    transfer_date = db.Column(db.Date, nullable=False, default=date.today)
    reason = db.Column(db.String(255), nullable=False)
    requested_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    remarks = db.Column(db.Text)

    asset = db.relationship("Asset", back_populates="transfers")
    previous_employee = db.relationship("Employee", foreign_keys=[previous_employee_id])
    new_employee = db.relationship("Employee", foreign_keys=[new_employee_id])
    previous_unit = db.relationship("Unit", foreign_keys=[previous_unit_id])
    new_unit = db.relationship("Unit", foreign_keys=[new_unit_id])
    previous_location = db.relationship("Location", foreign_keys=[previous_location_id])
    new_location = db.relationship("Location", foreign_keys=[new_location_id])
    requested_by = db.relationship("User", foreign_keys=[requested_by_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])


class MaintenanceRecord(db.Model, TimestampMixin):
    __table_args__ = (db.Index("uq_open_repair", "asset_id", unique=True,
                             sqlite_where=db.text("status = 'Open'"), postgresql_where=db.text("status = 'Open'")),)
    __tablename__ = "maintenance_records"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    issue = db.Column(db.Text, nullable=False)
    reported_date = db.Column(db.Date, nullable=False, default=date.today)
    sent_to_vendor = db.Column(db.Boolean, default=False)
    vendor = db.Column(db.String(160))
    repair_start = db.Column(db.Date)
    repair_end = db.Column(db.Date)
    repair_cost = db.Column(db.Numeric(12, 2))
    warranty_claim = db.Column(db.Boolean, default=False)
    engineer = db.Column(db.String(160))
    resolution = db.Column(db.Text)
    remarks = db.Column(db.Text)
    attachments_path = db.Column(db.String(255))
    status = db.Column(db.String(40), default="Open", nullable=False, index=True)

    asset = db.relationship("Asset", back_populates="maintenance_records")


class AssetHistory(db.Model, TimestampMixin):
    __tablename__ = "asset_history"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"))
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    location_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    event_type = db.Column(db.String(80), nullable=False, index=True)
    event_date = db.Column(db.Date, nullable=False, default=date.today, index=True)
    title = db.Column(db.String(220), nullable=False)
    details = db.Column(db.Text)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))

    asset = db.relationship("Asset", back_populates="history_entries")
    employee = db.relationship("Employee")
    unit = db.relationship("Unit")
    location = db.relationship("Location")
    created_by = db.relationship("User")


class EmployeeTransfer(db.Model, TimestampMixin):
    __tablename__ = "employee_transfers"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False, index=True)
    previous_department_id = db.Column(db.Integer, db.ForeignKey("departments.id"))
    new_department_id = db.Column(db.Integer, db.ForeignKey("departments.id"))
    previous_designation = db.Column(db.String(120))
    new_designation = db.Column(db.String(120))
    previous_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    new_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"))
    previous_location_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    new_location_id = db.Column(db.Integer, db.ForeignKey("locations.id"))
    transfer_date = db.Column(db.Date, nullable=False, default=date.today)
    assets_move_with_employee = db.Column(db.Boolean, default=True)
    remarks = db.Column(db.Text)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))

    employee = db.relationship("Employee", foreign_keys=[employee_id])
    previous_department = db.relationship("Department", foreign_keys=[previous_department_id])
    new_department = db.relationship("Department", foreign_keys=[new_department_id])
    previous_unit = db.relationship("Unit", foreign_keys=[previous_unit_id])
    new_unit = db.relationship("Unit", foreign_keys=[new_unit_id])
    previous_location = db.relationship("Location", foreign_keys=[previous_location_id])
    new_location = db.relationship("Location", foreign_keys=[new_location_id])
    created_by = db.relationship("User")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    action = db.Column(db.String(120), nullable=False, index=True)
    entity_type = db.Column(db.String(120), nullable=False, index=True)
    entity_id = db.Column(db.String(120), nullable=False, index=True)
    old_value = db.Column(db.Text)
    new_value = db.Column(db.Text)
    ip_address = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    user = db.relationship("User")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(40), default="info")
    link = db.Column(db.String(255))
    read_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    user = db.relationship("User", backref="notifications")


class SystemSetting(db.Model, TimestampMixin):
    __tablename__ = "system_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(120), unique=True, nullable=False, index=True)
    value = db.Column(db.Text)
    description = db.Column(db.String(255))
