# PostgreSQL data architecture

The application uses Django ORM migrations to create the PostgreSQL schema.

## Master data
- `Department` — organizational unit
- `Location` — office/unit/city
- `Vendor` — supplier and contact information
- `Employee` — employee identity, department and location

## Asset lifecycle
- `Asset` — unique asset ID, type, serial, dates, ownership, risk and compliance
- `AssignmentHistory` — append-only custody events: Assigned / Returned / Transferred
- `MaintenanceRecord` — service work, priority, dates, vendor and costs
- `Ticket` — support issues linked to assets/requesters
- `AuditLog` — user, action, object, IP and timestamp

This separation avoids duplicated employee/department/vendor strings and supports future reporting, role-based permissions and integrations with HR/identity systems.
