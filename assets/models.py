from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse

class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        abstract = True

class Department(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=30, unique=True)
    manager_name = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class Location(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    city = models.CharField(max_length=100, blank=True)
    unit = models.CharField(max_length=120, blank=True)
    def __str__(self): return self.name

class Vendor(TimeStampedModel):
    name = models.CharField(max_length=160, unique=True)
    contact_person = models.CharField(max_length=160, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    def __str__(self): return self.name

class Employee(TimeStampedModel):
    employee_code = models.CharField(max_length=50, unique=True)
    full_name = models.CharField(max_length=160)
    email = models.EmailField(blank=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="employees")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="employees")
    designation = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return f"{self.full_name} ({self.employee_code})"

class Asset(TimeStampedModel):
    STATUS_CHOICES = [(x,x) for x in ["Assigned","Available","Maintenance","Retired","Lost","Disposed","In Stock"]]
    RISK_CHOICES = [(x,x) for x in ["Low","Medium","High","Critical"]]
    COMPLIANCE_CHOICES = [(x,x) for x in ["Compliant","At Risk","Non-Compliant","Unknown"]]
    asset_id = models.CharField(max_length=50, unique=True)
    asset_type = models.CharField(max_length=120, db_index=True)
    asset_name = models.CharField(max_length=160, blank=True)
    serial_number = models.CharField(max_length=120, unique=True, null=True, blank=True)
    assigned_to = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    location = models.ForeignKey(Location, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    acquisition_date = models.DateField(null=True, blank=True)
    warranty_expiry_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="Available")
    risk_level = models.CharField(max_length=20, choices=RISK_CHOICES, default="Low")
    maintenance_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    license_expiry_date = models.DateField(null=True, blank=True)
    vendor = models.ForeignKey(Vendor, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    compliance_status = models.CharField(max_length=30, choices=COMPLIANCE_CHOICES, default="Unknown")
    specifications = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)

    def get_absolute_url(self): return reverse("asset_detail", args=[self.pk])
    def __str__(self): return f"{self.asset_id} - {self.asset_type}"

class AssignmentHistory(TimeStampedModel):
    ACTION_CHOICES = [(x,x) for x in ["Assigned","Returned","Transferred"]]
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="assignment_history")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="assignment_history")
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    assigned_at = models.DateTimeField()
    returned_at = models.DateTimeField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    performed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)

class MaintenanceRecord(TimeStampedModel):
    STATUS_CHOICES = [(x,x) for x in ["Open","In Progress","Completed","Cancelled"]]
    PRIORITY_CHOICES = [(x,x) for x in ["Low","Medium","High","Critical"]]
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="maintenance_records")
    issue = models.CharField(max_length=220)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="Medium")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Open")
    vendor = models.ForeignKey(Vendor, null=True, blank=True, on_delete=models.SET_NULL)
    scheduled_date = models.DateField(null=True, blank=True)
    completed_date = models.DateField(null=True, blank=True)
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notes = models.TextField(blank=True)

class Ticket(TimeStampedModel):
    STATUS_CHOICES = [(x,x) for x in ["Open","In Progress","Resolved","Closed"]]
    PRIORITY_CHOICES = [(x,x) for x in ["Low","Medium","High","Critical"]]
    ticket_no = models.CharField(max_length=40, unique=True)
    title = models.CharField(max_length=220)
    description = models.TextField(blank=True)
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    requester = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Open")
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="Medium")
    assigned_to = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="tickets")
    resolved_at = models.DateTimeField(null=True, blank=True)

class AuditLog(models.Model):
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=120)
    model_name = models.CharField(max_length=120)
    object_id = models.CharField(max_length=80, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
