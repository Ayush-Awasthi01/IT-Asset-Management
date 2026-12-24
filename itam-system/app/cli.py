from datetime import date, timedelta

import click

from app.extensions import db
from app.models import (
    Asset,
    AssetCategory,
    Company,
    Department,
    Employee,
    Location,
    Permission,
    Role,
    SystemSetting,
    Unit,
    User,
)
from app.services.lifecycle import assign_asset, return_asset, resign_employee, start_maintenance, complete_maintenance, transfer_employee

DEFAULT_PERMISSIONS = [
    ("dashboard.view", "View dashboard"),
    ("users.manage", "Manage users"),
    ("roles.manage", "Manage roles and permissions"),
    ("employees.view", "View employees"),
    ("employees.manage", "Manage employees"),
    ("assets.view", "View assets"),
    ("assets.manage", "Manage assets and lifecycle"),
    ("reports.view", "View and export reports"),
    ("imports.manage", "Import data"),
    ("audit.view", "View audit logs"),
    ("settings.manage", "Manage system settings"),
]

ROLE_PERMISSION_MAP = {
    "Super Admin": [name for name, _ in DEFAULT_PERMISSIONS],
    "IT Admin": [
        "dashboard.view",
        "employees.view",
        "assets.view",
        "assets.manage",
        "reports.view",
        "imports.manage",
        "audit.view",
    ],
    "HR": ["dashboard.view", "employees.view", "employees.manage", "assets.view", "reports.view"],
    "Unit Manager": ["dashboard.view", "employees.view", "assets.view", "reports.view"],
    "Viewer": ["dashboard.view", "employees.view", "assets.view", "reports.view"],
}

CATEGORY_NAMES = [
    "Laptop",
    "Desktop",
    "Monitor",
    "Keyboard",
    "Mouse",
    "Printer",
    "Scanner",
    "Mobile",
    "Tablet",
    "Headset",
    "Docking Station",
    "UPS",
    "Router",
    "Switch",
    "Projector",
    "Server",
    "Other",
]


def register_commands(app):
    @app.cli.command("init-db")
    def init_db_command():
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("seed-data")
    def seed_data_command():
        if app.config.get("PRODUCTION"):
            raise click.ClickException("Use bootstrap in production.")
        password = app.config["DEFAULT_ADMIN_PASSWORD"] or click.prompt("Demo password", hide_input=True, confirmation_prompt=True)
        seed_defaults(password)
        db.session.commit()
        click.echo("Seed data installed.")

    @app.cli.command("bootstrap")
    def bootstrap():
        """Initialize an empty production database without synthetic records."""
        if User.query.first():
            click.echo("Users already configured.")
            return
        password = app.config["DEFAULT_ADMIN_PASSWORD"] or click.prompt("Initial password", hide_input=True, confirmation_prompt=True)
        if len(password) < 16 or password == "change-me-immediately":
            raise click.ClickException("Supply a unique password of at least 16 characters.")
        seed_defaults(password, baseline_only=True)
        db.session.commit()


def get_or_create(model, defaults=None, **lookup):
    obj = model.query.filter_by(**lookup).first()
    if obj:
        return obj
    obj = model(**lookup, **(defaults or {}))
    db.session.add(obj)
    db.session.flush()
    return obj


def seed_defaults(admin_password, with_demo=True, baseline_only=False):
    """Create baseline data (roles, master data, employees, assets).

    When ``with_demo`` is true the worked Section-38 lifecycle scenario is also
    replayed so a freshly seeded database has a realistic asset history. Tests
    pass ``with_demo=False`` to start from pristine, fully-available inventory.
    """
    permissions = {}
    for name, label in DEFAULT_PERMISSIONS:
        permissions[name] = get_or_create(Permission, name=name, defaults={"label": label})

    roles = {}
    for role_name, permission_names in ROLE_PERMISSION_MAP.items():
        role = get_or_create(Role, name=role_name, defaults={"description": f"{role_name} role"})
        role.permissions = [permissions[name] for name in permission_names]
        roles[role_name] = role

    admin = User.query.filter_by(username="admin").first()
    if not admin:
        admin = User(
            username="admin",
            email="admin@example.com",
            full_name="System Administrator",
            role=roles["Super Admin"],
            active=True,
        )
        admin.set_password(admin_password)
        admin.must_change_password = baseline_only or with_demo
        db.session.add(admin)
        db.session.flush()

    if baseline_only:
        get_or_create(Role,name="Employee",defaults={"description":"Personal equipment and support only"})
        for name in CATEGORY_NAMES:
            get_or_create(AssetCategory, name=name)
        return

    company = get_or_create(Company, name="ABC Corporation", defaults={"legal_name": "ABC Corporation Pvt Ltd"})
    unit1 = get_or_create(Unit, company=company, name="Unit 1", defaults={"code": "U1"})
    unit2 = get_or_create(Unit, company=company, name="Unit 2", defaults={"code": "U2"})
    unit3 = get_or_create(Unit, company=company, name="Unit 3", defaults={"code": "U3"})

    kanpur = get_or_create(
        Location,
        unit=unit1,
        name="Kanpur Head Office",
        defaults={"location_type": "Office", "building": "Main Building", "floor": "Floor 2", "city": "Kanpur"},
    )
    noida = get_or_create(
        Location,
        unit=unit2,
        name="Noida Plant",
        defaults={"location_type": "Plant", "building": "Building A", "floor": "Floor 3", "seat": "IT-305", "city": "Noida"},
    )
    delhi = get_or_create(
        Location,
        unit=unit2,
        name="Delhi Office",
        defaults={"location_type": "Office", "building": "Tower 2", "floor": "Floor 5", "city": "Delhi"},
    )
    pune = get_or_create(
        Location,
        unit=unit3,
        name="Pune Office",
        defaults={"location_type": "Office", "building": "West Wing", "floor": "Floor 1", "city": "Pune"},
    )

    departments = {
        name: get_or_create(Department, company=company, name=name, defaults={"unit": unit1 if name != "HR" else unit2})
        for name in ["IT", "HR", "Editorial", "Finance"]
    }

    categories = {name: get_or_create(AssetCategory, name=name) for name in CATEGORY_NAMES}

    employees = []
    employee_specs = [
        ("EMP001", "Rahul", "Sharma", "rahul.sharma@example.com", departments["IT"], unit1, kanpur, "Engineer"),
        ("EMP002", "Mohit", "Verma", "mohit.verma@example.com", departments["IT"], unit2, noida, "Senior Engineer"),
        ("EMP003", "Neha", "Singh", "neha.singh@example.com", departments["Finance"], unit3, pune, "Analyst"),
        ("EMP004", "Anita", "Gupta", "anita.gupta@example.com", departments["HR"], unit2, delhi, "HR Manager"),
        ("EMP005", "Vikram", "Patel", "vikram.patel@example.com", departments["Editorial"], unit1, kanpur, "Editor"),
        ("EMP006", "Sonia", "Mehra", "sonia.mehra@example.com", departments["IT"], unit2, noida, "Support Lead"),
        ("EMP007", "Amit", "Khan", "amit.khan@example.com", departments["Finance"], unit1, kanpur, "Accountant"),
        ("EMP008", "Pooja", "Rao", "pooja.rao@example.com", departments["Editorial"], unit2, delhi, "Designer"),
        ("EMP009", "Karan", "Malhotra", "karan.malhotra@example.com", departments["IT"], unit3, pune, "Network Engineer"),
        ("EMP010", "Isha", "Nair", "isha.nair@example.com", departments["HR"], unit3, pune, "HR Executive"),
    ]
    for employee_id, first, last, email, department, unit, location, designation in employee_specs:
        employee = Employee.query.filter_by(employee_id=employee_id).first()
        if not employee:
            employee = Employee(
                employee_id=employee_id,
                first_name=first,
                last_name=last,
                email=email,
                department=department,
                company=company,
                unit=unit,
                location=location,
                designation=designation,
                employee_type="Full Time",
                joining_date=date.today() - timedelta(days=365),
                employment_status="Active",
            )
            employee.mark_name()
            db.session.add(employee)
            db.session.flush()
        employees.append(employee)

    asset_specs = [
        ("AST001", "TAG001", "DL123456789", "Laptop", "Dell", "Latitude 5440", "Intel i7", "16 GB", "512 GB SSD", "Windows 11"),
        ("AST002", "TAG002", "DL223456789", "Monitor", "Dell", "P2422H", "", "", "", ""),
        ("AST003", "TAG003", "HP123456789", "Keyboard", "HP", "K1500", "", "", "", ""),
        ("AST004", "TAG004", "MS123456789", "Mouse", "Dell", "MS116", "", "", "", ""),
        ("AST005", "TAG005", "HS123456789", "Headset", "Jabra", "Evolve 20", "", "", "", ""),
        ("AST006", "TAG006", "DL323456789", "Laptop", "Dell", "Latitude 5430", "Intel i5", "16 GB", "512 GB SSD", "Windows 11"),
        ("AST007", "TAG007", "HP223456789", "Desktop", "HP", "EliteDesk", "Intel i5", "8 GB", "1 TB HDD", "Windows 10"),
        ("AST008", "TAG008", "LN123456789", "Laptop", "Lenovo", "ThinkPad E14", "Intel i5", "16 GB", "512 GB SSD", "Windows 11"),
        ("AST009", "TAG009", "AP123456789", "Mobile", "Apple", "iPhone 13", "", "", "128 GB", "iOS"),
        ("AST010", "TAG010", "SM123456789", "Tablet", "Samsung", "Tab S8", "", "8 GB", "128 GB", "Android"),
        ("AST011", "TAG011", "PR123456789", "Printer", "HP", "LaserJet", "", "", "", ""),
        ("AST012", "TAG012", "SC123456789", "Scanner", "Canon", "DR-C225", "", "", "", ""),
        ("AST013", "TAG013", "DK123456789", "Docking Station", "Dell", "WD19", "", "", "", ""),
        ("AST014", "TAG014", "UP123456789", "UPS", "APC", "Back-UPS", "", "", "", ""),
        ("AST015", "TAG015", "RT123456789", "Router", "Cisco", "ISR", "", "", "", ""),
        ("AST016", "TAG016", "SW123456789", "Switch", "Cisco", "Catalyst", "", "", "", ""),
        ("AST017", "TAG017", "PJ123456789", "Projector", "Epson", "EB-X49", "", "", "", ""),
        ("AST018", "TAG018", "SR123456789", "Server", "Dell", "PowerEdge R550", "Xeon", "64 GB", "2 TB SSD", "Ubuntu"),
        ("AST019", "TAG019", "MN123456789", "Monitor", "LG", "24MP400", "", "", "", ""),
        ("AST020", "TAG020", "DL423456789", "Laptop", "Dell", "Latitude 7420", "Intel i7", "16 GB", "1 TB SSD", "Windows 11"),
    ]
    assets = []
    for index, spec in enumerate(asset_specs):
        asset_id, tag, serial, category_name, brand, model, processor, ram, storage, os_name = spec
        asset = Asset.query.filter_by(asset_id=asset_id).first()
        if not asset:
            location = [kanpur, noida, delhi, pune][index % 4]
            asset = Asset(
                asset_id=asset_id,
                asset_tag=tag,
                serial_number=serial,
                category=categories[category_name],
                asset_type=category_name,
                brand=brand,
                model=model,
                manufacturer=brand,
                processor=processor or None,
                ram=ram or None,
                storage=storage or None,
                operating_system=os_name or None,
                purchase_date=date.today() - timedelta(days=180 + index),
                purchase_price=75000 if category_name == "Laptop" else 15000,
                vendor="Acme IT Supplies",
                invoice_number=f"INV-{1000 + index}",
                warranty_start_date=date.today() - timedelta(days=180 + index),
                warranty_end_date=date.today() + timedelta(days=540 - index),
                current_status="Available",
                current_unit=location.unit,
                current_location=location,
            )
            db.session.add(asset)
            db.session.flush()
        assets.append(asset)

    if with_demo and not assets[0].assignments:
        assign_asset(assets[0], employees[0], unit=unit1, location=kanpur, actor=admin, remarks="Initial allocation")
        assign_asset(assets[1], employees[0], unit=unit1, location=kanpur, actor=admin, remarks="Desk monitor")
        assign_asset(assets[2], employees[0], unit=unit1, location=kanpur, actor=admin, remarks="Keyboard")
        assign_asset(assets[3], employees[0], unit=unit1, location=kanpur, actor=admin, remarks="Mouse")
        assign_asset(assets[4], employees[0], unit=unit1, location=kanpur, actor=admin, remarks="Headset")
        assign_asset(assets[5], employees[5], unit=unit2, location=noida, actor=admin, remarks="Support laptop")
        resign_employee(employees[0], date.today(), "Demo resignation", actor=admin)
        return_asset(assets[0], condition="Good", actor=admin, remarks="Rahul returned the laptop")
        return_asset(assets[1], condition="Good", actor=admin, remarks="Monitor returned during demo clearance")
        assign_asset(assets[0], employees[1], unit=unit2, location=noida, actor=admin, remarks="Reassigned after clearance")
        transfer_employee(employees[1], new_unit=unit3, new_location=pune, assets_move_with_employee=True, remarks="Moved to Pune", actor=admin)
        return_asset(assets[0], condition="Requires Repair", actor=admin, remarks="Keyboard issue reported")
        repair = start_maintenance(assets[0], "Keyboard intermittent failure", vendor="Dell Service", engineer="Ravi Kumar", actor=admin)
        complete_maintenance(repair, "Keyboard assembly replaced and diagnostics passed.", actor=admin)
        assign_asset(assets[0], employees[2], unit=unit3, location=pune, actor=admin, remarks="Assigned after repair")

    get_or_create(SystemSetting, key="asset_tag_prefix", defaults={"value": "AST", "description": "Default asset ID prefix"})
    get_or_create(SystemSetting, key="clearance_required", defaults={"value": "true", "description": "Require asset clearance for resignations"})
