import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from assets.models import Asset, Employee, Department, Location, Vendor

DATE_FORMATS = ["%m/%d/%y", "%m/%d/%Y", "%Y-%m-%d"]

def parse_date(value):
    if not value or str(value).strip().lower() in {"nan", "none"}: return None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try: return datetime.strptime(text, fmt).date()
        except ValueError: pass
    return None

def money(value):
    try: return Decimal(str(value)) if value not in (None, "", "nan") else Decimal("0")
    except InvalidOperation: return Decimal("0")

class Command(BaseCommand):
    help = "Import the provided IT asset CSV into PostgreSQL. Existing Asset IDs are updated."
    def add_arguments(self, parser): parser.add_argument("csv_path")
    @transaction.atomic
    def handle(self, *args, **options):
        path=options["csv_path"]
        try: fh=open(path,newline="",encoding="utf-8-sig")
        except OSError as e: raise CommandError(str(e))
        with fh:
            reader=csv.DictReader(fh); count=0
            for row in reader:
                dept_name=row.get("Department") or "Unassigned"
                dept,_=Department.objects.get_or_create(name=dept_name, defaults={"code":dept_name[:20].upper().replace(" ","-")})
                loc_name=row.get("Location") or "Unknown"
                loc,_=Location.objects.get_or_create(name=loc_name)
                vendor_name=row.get("Vendor Name") or "Unknown"
                vendor,_=Vendor.objects.get_or_create(name=vendor_name)
                emp_name=row.get("Assigned To") or ""
                employee=None
                if emp_name:
                    employee,_=Employee.objects.get_or_create(full_name=emp_name, department=dept, location=loc, defaults={"employee_code":f"IMP-{abs(hash(emp_name))%10**8:08d}"})
                asset_id=row.get("Asset ID")
                if not asset_id: continue
                obj,_=Asset.objects.update_or_create(asset_id=asset_id, defaults={
                    "asset_type":row.get("Asset Type") or "Other", "asset_name":row.get("Asset Type") or "", "assigned_to":employee,
                    "department":dept, "location":loc, "acquisition_date":parse_date(row.get("Acquisition Date")),
                    "warranty_expiry_date":parse_date(row.get("Warranty Expiry Date")), "status":row.get("Status") or "Available",
                    "risk_level":row.get("Risk Level") or "Low", "maintenance_cost":money(row.get("Maintenance Cost")),
                    "license_expiry_date":parse_date(row.get("License Expiry Date")), "vendor":vendor,
                    "compliance_status":row.get("Compliance Status") or "Unknown",
                })
                count+=1
        self.stdout.write(self.style.SUCCESS(f"Imported/updated {count} assets."))
import csv
import hashlib
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from assets.models import (
    Asset,
    Department,
    Employee,
    Location,
    Vendor,
)


class Command(BaseCommand):
    help = "Import IT assets from a CSV file."

    def add_arguments(self, parser):
        parser.add_argument(
            "csv_file",
            type=str,
            help="Path to the CSV file.",
        )

    def clean(self, value):
        if value is None:
            return ""

        return str(value).strip()

    def parse_date(self, value):
        value = self.clean(value)

        if not value:
            return None

        formats = [
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%m/%d/%Y",
        ]

        for date_format in formats:
            try:
                return datetime.strptime(
                    value,
                    date_format,
                ).date()
            except ValueError:
                continue

        return None

    def parse_decimal(self, value):
        value = self.clean(value)

        if not value:
            return Decimal("0")

        value = (
            value
            .replace(",", "")
            .replace("₹", "")
            .replace("$", "")
        )

        try:
            return Decimal(value)
        except InvalidOperation:
            return Decimal("0")

    def make_employee_code(self, name):
        """
        Generate a deterministic employee code from the employee name.
        """

        normalized = self.clean(name).lower()

        digest = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()[:10].upper()

        return f"IMP-{digest}"

    def get_unique_employee_code(self, name):
        """
        Make sure the generated employee code is unique.
        """

        base_code = self.make_employee_code(name)

        code = base_code
        counter = 1

        while Employee.objects.filter(
            employee_code=code
        ).exists():

            code = f"{base_code[:18]}-{counter}"

            counter += 1

        return code

    def get_department(self, name):
        name = self.clean(name)

        if not name:
            name = "Unassigned"

        department, _ = Department.objects.get_or_create(
            name=name,
            defaults={
                "code": self.make_code(name),
            },
        )

        return department

    def make_code(self, value):
        normalized = self.clean(value).upper()

        code = "".join(
            character
            for character in normalized
            if character.isalnum()
        )

        return code[:30] or "GENERAL"

    def get_location(self, name):
        name = self.clean(name)

        if not name:
            name = "Unassigned"

        location, _ = Location.objects.get_or_create(
            name=name,
        )

        return location

    def get_vendor(self, name):
        name = self.clean(name)

        if not name:
            name = "Unknown Vendor"

        vendor, _ = Vendor.objects.get_or_create(
            name=name,
        )

        return vendor

    def get_employee(
        self,
        name,
        department,
        location,
    ):
        name = self.clean(name)

        if not name:
            return None

        # First try to find an employee by name + department + location.
        employee = (
            Employee.objects
            .filter(
                full_name__iexact=name,
                department=department,
                location=location,
            )
            .first()
        )

        if employee:
            return employee

        # Next try the employee name alone.
        employee = (
            Employee.objects
            .filter(full_name__iexact=name)
            .first()
        )

        if employee:
            return employee

        # No employee found — create one.
        employee_code = self.get_unique_employee_code(name)

        return Employee.objects.create(
            employee_code=employee_code,
            full_name=name,
            department=department,
            location=location,
            is_active=True,
        )

    @transaction.atomic
    def handle(self, *args, **options):

        csv_file = options["csv_file"]

        try:
            file_handle = open(
                csv_file,
                "r",
                encoding="utf-8-sig",
                newline="",
            )
        except FileNotFoundError:
            raise CommandError(
                f"CSV file not found: {csv_file}"
            )

        created = 0
        updated = 0
        skipped = 0

        with file_handle:

            reader = csv.DictReader(file_handle)

            required_columns = {
                "Asset ID",
                "Asset Type",
                "Assigned To",
                "Department",
                "Acquisition Date",
                "Warranty Expiry Date",
                "Status",
                "Risk Level",
                "Maintenance Cost",
                "License Expiry Date",
                "Vendor Name",
                "Location",
                "Compliance Status",
            }

            actual_columns = set(
                reader.fieldnames or []
            )

            missing_columns = (
                required_columns - actual_columns
            )

            if missing_columns:
                raise CommandError(
                    "CSV is missing columns: "
                    + ", ".join(sorted(missing_columns))
                )

            for row_number, row in enumerate(
                reader,
                start=2,
            ):

                try:

                    asset_id = self.clean(
                        row.get("Asset ID")
                    )

                    if not asset_id:
                        skipped += 1
                        continue

                    asset_type = self.clean(
                        row.get("Asset Type")
                    )

                    employee_name = self.clean(
                        row.get("Assigned To")
                    )

                    department_name = self.clean(
                        row.get("Department")
                    )

                    vendor_name = self.clean(
                        row.get("Vendor Name")
                    )

                    location_name = self.clean(
                        row.get("Location")
                    )

                    department = self.get_department(
                        department_name
                    )

                    location = self.get_location(
                        location_name
                    )

                    vendor = self.get_vendor(
                        vendor_name
                    )

                    employee = self.get_employee(
                        employee_name,
                        department,
                        location,
                    )

                    defaults = {
                        "asset_type": asset_type,
                        "assigned_to": employee,
                        "department": department,
                        "location": location,

                        "acquisition_date": self.parse_date(
                            row.get("Acquisition Date")
                        ),

                        "warranty_expiry_date": self.parse_date(
                            row.get("Warranty Expiry Date")
                        ),

                        "status": self.clean(
                            row.get("Status")
                        ) or "Available",

                        "risk_level": self.clean(
                            row.get("Risk Level")
                        ) or "Low",

                        "maintenance_cost": self.parse_decimal(
                            row.get("Maintenance Cost")
                        ),

                        "license_expiry_date": self.parse_date(
                            row.get("License Expiry Date")
                        ),

                        "vendor": vendor,

                        "compliance_status": self.clean(
                            row.get("Compliance Status")
                        ) or "Unknown",
                    }

                    asset, was_created = (
                        Asset.objects.update_or_create(
                            asset_id=asset_id,
                            defaults=defaults,
                        )
                    )

                    if was_created:
                        created += 1
                    else:
                        updated += 1

                except Exception as exc:

                    raise CommandError(
                        f"Error on CSV row {row_number}: "
                        f"{exc}"
                    ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                "CSV import completed successfully."
            )
        )

        self.stdout.write(
            f"Assets created: {created}"
        )

        self.stdout.write(
            f"Assets updated: {updated}"
        )

        self.stdout.write(
            f"Rows skipped: {skipped}"
        )

        self.stdout.write(
            f"Total assets in database: "
            f"{Asset.objects.count()}"
        )