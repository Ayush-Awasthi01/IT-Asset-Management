from django.contrib import admin
from .models import Department, Location, Vendor, Employee, Asset, AssignmentHistory, MaintenanceRecord, Ticket, AuditLog
admin.site.register([Department, Location, Vendor, Employee, Asset, AssignmentHistory, MaintenanceRecord, Ticket, AuditLog])
