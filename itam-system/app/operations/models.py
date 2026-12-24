from datetime import datetime
from app.extensions import db


class Row(db.Model):
    __abstract__ = True
    id = db.Column(db.Integer, primary_key=True)
    created = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class Profile(Row):
    __tablename__ = "ops_profile"
    user_id = db.Column(db.ForeignKey("users.id"), unique=True, nullable=False)
    employee_id = db.Column(db.ForeignKey("employees.id"), unique=True)
    employee = db.relationship("Employee")
    user = db.relationship("User")
    factor = db.Column(db.Text)
    pending = db.Column(db.Text)
    last_step = db.Column(db.BigInteger)
    provider = db.Column(db.String(20))
    subject = db.Column(db.String(255))
    __table_args__ = (db.UniqueConstraint("provider","subject"),)


class Device(Row):
    __tablename__ = "ops_device"
    user_id = db.Column(db.ForeignKey("users.id"), nullable=False,index=True)
    token = db.Column(db.String(64), unique=True, nullable=False)
    agent = db.Column(db.String(180))
    ip = db.Column(db.String(80))
    expires = db.Column(db.DateTime, nullable=False)
    revoked = db.Column(db.Boolean, default=False, nullable=False)


class Ticket(Row):
    __tablename__ = "ops_ticket"
    owner_id = db.Column(db.ForeignKey("users.id"), nullable=False,index=True)
    owner = db.relationship("User",foreign_keys=[owner_id])
    technician_id = db.Column(db.ForeignKey("users.id"))
    technician = db.relationship("User",foreign_keys=[technician_id])
    asset_id = db.Column(db.ForeignKey("assets.id"))
    asset = db.relationship("Asset")
    title = db.Column(db.String(160),nullable=False)
    details = db.Column(db.Text)
    priority = db.Column(db.String(20),nullable=False)
    due = db.Column(db.DateTime,nullable=False,index=True)
    resolved = db.Column(db.DateTime)
    resolution = db.Column(db.Text)


class Segment(Row):
    __tablename__ = "ops_segment"
    unit_id = db.Column(db.ForeignKey("units.id"),nullable=False)
    unit = db.relationship("Unit")
    cidr = db.Column(db.String(50),nullable=False)
    vlan = db.Column(db.Integer,nullable=False)
    start = db.Column(db.String(45))
    end = db.Column(db.String(45))
    __table_args__ = (db.UniqueConstraint("unit_id","cidr"),db.CheckConstraint("vlan BETWEEN 1 AND 4094",name="vlan_range"))


class License(Row):
    __tablename__ = "ops_license"
    product = db.Column(db.String(150),nullable=False)
    seats = db.Column(db.Integer,nullable=False)
    expires = db.Column(db.Date,nullable=False)
    annual_cost = db.Column(db.Numeric(14,2),nullable=False)
    installations = db.relationship("Installation",back_populates="license")
    __table_args__ = (db.CheckConstraint("seats > 0 AND annual_cost >= 0",name="license_bounds"),)


class Installation(Row):
    __tablename__ = "ops_installation"
    license_id = db.Column(db.ForeignKey("ops_license.id"),nullable=False)
    license = db.relationship("License",back_populates="installations")
    asset_id = db.Column(db.ForeignKey("assets.id"),nullable=False)
    asset = db.relationship("Asset")
    __table_args__ = (db.UniqueConstraint("license_id","asset_id"),)


class Vendor(Row):
    __tablename__ = "ops_vendor"
    name = db.Column(db.String(150),unique=True,nullable=False)
    contact = db.Column(db.String(150))
    orders = db.relationship("Proposal",back_populates="vendor")


class Proposal(Row):
    __tablename__ = "ops_proposal"
    kind = db.Column(db.String(20),nullable=False)
    status = db.Column(db.String(20),nullable=False,default="Pending",index=True)
    requester_id = db.Column(db.ForeignKey("users.id"),nullable=False)
    requester = db.relationship("User",foreign_keys=[requester_id])
    approver_id = db.Column(db.ForeignKey("users.id"))
    approver = db.relationship("User",foreign_keys=[approver_id])
    decision = db.Column(db.Text)
    reason = db.Column(db.Text,nullable=False)
    employee_id = db.Column(db.ForeignKey("employees.id"))
    employee = db.relationship("Employee")
    asset_id = db.Column(db.ForeignKey("assets.id"))
    asset = db.relationship("Asset")
    original_holder = db.Column(db.Integer)
    vendor_id = db.Column(db.ForeignKey("ops_vendor.id"))
    vendor = db.relationship("Vendor",back_populates="orders")
    quote = db.Column(db.String(120))
    price = db.Column(db.Numeric(12,2))
    quantity = db.Column(db.Integer)
    expected = db.Column(db.Date)
    invoice = db.Column(db.String(120))
    received = db.Column(db.Date)
    __table_args__ = (db.CheckConstraint("requester_id <> approver_id",name="distinct_approver"),
        db.CheckConstraint("kind <> 'Purchase' OR (quantity IS NOT NULL AND quantity BETWEEN 1 AND 10000 AND price IS NOT NULL AND price > 0 AND vendor_id IS NOT NULL)",name="purchase_bounds"),)

    @property
    def total(self):
        return self.quantity * self.price if self.quantity else None


class Receipt(Row):
    __tablename__ = "ops_receipt"
    assignment_id = db.Column(db.ForeignKey("asset_assignments.id"),unique=True,nullable=False)
    user_id = db.Column(db.ForeignKey("users.id"),nullable=False)


class Inspection(Row):
    __tablename__ = "ops_inspection"
    unit_id = db.Column(db.ForeignKey("units.id"),nullable=False)
    unit = db.relationship("Unit")
    closed = db.Column(db.DateTime)
    items = db.relationship("Observation",back_populates="inspection")


class Observation(Row):
    __tablename__ = "ops_observation"
    inspection_id = db.Column(db.ForeignKey("ops_inspection.id"),nullable=False)
    inspection = db.relationship("Inspection",back_populates="items")
    asset_id = db.Column(db.ForeignKey("assets.id"),nullable=False)
    asset = db.relationship("Asset")
    expected = db.Column(db.Boolean,nullable=False)
    seen = db.Column(db.DateTime)
    observer_id = db.Column(db.ForeignKey("users.id"))
    resolution = db.Column(db.Text)
    __table_args__ = (db.UniqueConstraint("inspection_id","asset_id"),)


class Coverage(Row):
    __tablename__ = "ops_coverage"
    asset_id = db.Column(db.ForeignKey("assets.id"),unique=True,nullable=False)
    asset = db.relationship("Asset")
    policy = db.Column(db.String(120))
    expiry = db.Column(db.Date)
    photo = db.Column(db.String(255))


class Reminder(Row):
    __tablename__ = "ops_reminder"
    reference = db.Column(db.String(140),unique=True,nullable=False)


class Seal(Row):
    __tablename__ = "ops_seal"
    audit_id = db.Column(db.ForeignKey("audit_logs.id"),unique=True,nullable=False)
    signature = db.Column(db.String(64),nullable=False)
