from datetime import date

from app.extensions import db
from app.models import (
    Asset, RETURN_CONDITIONS,
    AssetAssignment,
    AssetHistory,
    AssetReturn,
    AssetTransfer,
    EmployeeTransfer,
    MaintenanceRecord,
)
from app.services.audit import log_action, snapshot
from app.services.notifications import notify_permission


class BusinessRuleError(ValueError):
    pass


def lock_asset(asset):
    if asset is None:
        raise BusinessRuleError("Unknown asset.")
    db.session.flush()
    if Asset.query.filter_by(id=asset.id, is_deleted=False).with_for_update().populate_existing().first() is None:
        raise BusinessRuleError("Unknown asset.")


def actor_id(actor):
    return actor.id if actor else None


def add_history(asset, event_type, title, details=None, employee=None, unit=None, location=None, event_date=None, actor=None):
    db.session.flush()
    history = AssetHistory(
        asset_id=asset.id,
        employee_id=employee.id if employee else None,
        unit_id=unit.id if unit else None,
        location_id=location.id if location else None,
        event_type=event_type,
        event_date=event_date or date.today(),
        title=title,
        details=details,
        created_by_id=actor_id(actor),
    )
    db.session.add(history)
    return history


def assign_asset(
    asset,
    employee,
    company=None,
    unit=None,
    location=None,
    assignment_date=None,
    expected_return_date=None,
    accessories_summary=None,
    remarks=None,
    actor=None,
):
    lock_asset(asset)
    if asset.active_assignment or asset.current_status == "Assigned":
        raise BusinessRuleError("Assigned assets must be returned or transferred first.")
    if asset.current_status != "Available":
        raise BusinessRuleError("Only available assets may be assigned.")
    if employee is None or employee.is_deleted:
        raise BusinessRuleError("Unknown employee.")
    if employee.employment_status not in {"Active", "On Leave", "Transferred"}:
        raise BusinessRuleError("Assets can only be assigned to active employees.")

    assignment_date = assignment_date or date.today()
    if expected_return_date and expected_return_date < assignment_date:
        raise BusinessRuleError("Expected return precedes assignment.")
    company = company or employee.company
    unit = unit or employee.unit
    location = location or employee.location
    old_state = snapshot(asset, ["current_status", "current_employee_id", "current_unit_id", "current_location_id"])

    assignment = AssetAssignment(
        asset=asset,
        employee=employee,
        company=company,
        unit=unit,
        location=location,
        assigned_by_id=actor_id(actor),
        assignment_date=assignment_date,
        expected_return_date=expected_return_date,
        accessories_summary=accessories_summary,
        remarks=remarks,
        active=True,
    )
    asset.current_status = "Assigned"
    asset.current_employee = employee
    asset.current_unit = unit
    asset.current_location = location
    db.session.add(assignment)
    add_history(
        asset,
        "Assignment",
        f"Assigned to {employee.full_name}",
        remarks,
        employee=employee,
        unit=unit,
        location=location,
        event_date=assignment_date,
        actor=actor,
    )
    log_action(
        "Asset assigned",
        "Asset",
        asset.asset_id,
        old_state,
        snapshot(asset, ["current_status", "current_employee_id", "current_unit_id", "current_location_id"]),
        actor,
    )
    notify_permission(
        "assets.manage",
        "Asset assigned",
        f"{asset.asset_id} was assigned to {employee.full_name}.",
        "success",
        f"/assets/{asset.id}",
    )
    return assignment


def return_asset(
    asset,
    employee=None,
    return_date=None,
    returned_to=None,
    condition=None,
    damage_description=None,
    charger_returned=False,
    bag_returned=False,
    mouse_returned=False,
    keyboard_returned=False,
    other_accessories=None,
    photos_path=None,
    remarks=None,
    actor=None,
):
    lock_asset(asset)
    if condition not in RETURN_CONDITIONS:
        raise BusinessRuleError("A returned asset must have a condition.")
    assignment = asset.active_assignment
    if not assignment:
        raise BusinessRuleError("Only actively assigned assets can be returned.")
    employee = employee or assignment.employee
    if employee.id != assignment.employee_id:
        raise BusinessRuleError("The return employee must match the active assignment.")

    return_date = return_date or date.today()
    if return_date < assignment.assignment_date or asset.current_status == "Under Repair":
        raise BusinessRuleError("Check the return date and complete open repairs first.")
    old_state = snapshot(asset, ["current_status", "current_employee_id", "current_unit_id", "current_location_id"])
    assignment.active = False
    assignment.returned_at = return_date
    return_record = AssetReturn(
        asset=asset,
        employee=employee,
        assignment=assignment,
        return_date=return_date,
        returned_to_id=actor_id(returned_to or actor),
        condition=condition,
        damage_description=damage_description,
        charger_returned=charger_returned,
        bag_returned=bag_returned,
        mouse_returned=mouse_returned,
        keyboard_returned=keyboard_returned,
        other_accessories=other_accessories,
        photos_path=photos_path,
        remarks=remarks,
    )
    asset.current_employee = None
    asset.current_status = "Under Repair" if condition in {"Damaged", "Requires Repair"} else "Available"
    db.session.add(return_record)
    add_history(
        asset,
        "Return",
        f"Returned by {employee.full_name}",
        f"Condition: {condition}. {remarks or ''}".strip(),
        employee=employee,
        unit=assignment.unit,
        location=assignment.location,
        event_date=return_date,
        actor=actor,
    )
    log_action(
        "Asset returned",
        "Asset",
        asset.asset_id,
        old_state,
        snapshot(asset, ["current_status", "current_employee_id", "current_unit_id", "current_location_id"]),
        actor,
    )
    notify_permission(
        "assets.manage",
        "Asset returned",
        f"{asset.asset_id} was returned by {employee.full_name}.",
        "info",
        f"/assets/{asset.id}",
    )
    return return_record


def transfer_asset(
    asset,
    new_employee=None,
    new_unit=None,
    new_location=None,
    transfer_date=None,
    reason=None,
    requested_by=None,
    approved_by=None,
    remarks=None,
    actor=None,
):
    lock_asset(asset)
    if asset.current_status not in {"Available", "Assigned", "In Transit"}:
        raise BusinessRuleError("Asset cannot be transferred in its current state.")
    if new_employee and (new_employee.is_deleted or new_employee.employment_status not in {"Active", "Transferred", "On Leave"}):
        raise BusinessRuleError("Choose an active employee.")
    if not any((new_employee, new_unit, new_location)):
        raise BusinessRuleError("Choose a destination.")
    if new_employee:
        new_unit = new_unit or new_employee.unit
        new_location = new_location or new_employee.location
    if not reason:
        raise BusinessRuleError("Transfer reason is required.")
    transfer_date = transfer_date or date.today()
    previous_employee = asset.current_employee
    previous_unit = asset.current_unit
    previous_location = asset.current_location
    old_state = snapshot(asset, ["current_status", "current_employee_id", "current_unit_id", "current_location_id"])

    transfer = AssetTransfer(
        asset=asset,
        previous_employee=previous_employee,
        new_employee=new_employee,
        previous_unit=previous_unit,
        new_unit=new_unit,
        previous_location=previous_location,
        new_location=new_location,
        transfer_date=transfer_date,
        reason=reason,
        requested_by_id=actor_id(requested_by or actor),
        approved_by_id=actor_id(approved_by),
        remarks=remarks,
    )
    db.session.add(transfer)

    active_assignment = asset.active_assignment
    if active_assignment and transfer_date < active_assignment.assignment_date:
        raise BusinessRuleError("Transfer precedes assignment.")
    if new_employee and (not active_assignment or new_employee.id != active_assignment.employee_id):
        if active_assignment:
            active_assignment.active = False
            active_assignment.returned_at = transfer_date
            db.session.flush()
        db.session.add(AssetAssignment(
            asset=asset, employee=new_employee, company=new_employee.company,
            unit=new_unit, location=new_location, assigned_by_id=actor_id(actor),
            assignment_date=transfer_date, active=True,
            accessories_summary=active_assignment.accessories_summary if active_assignment else None,
            remarks=f"Created by transfer: {reason}",
        ))

    asset.current_employee = new_employee if new_employee is not None else previous_employee
    asset.current_unit = new_unit if new_unit is not None else previous_unit
    asset.current_location = new_location if new_location is not None else previous_location
    asset.current_status = "Assigned" if asset.current_employee else "In Transit"
    add_history(
        asset,
        "Transfer",
        "Asset transferred",
        remarks or reason,
        employee=asset.current_employee,
        unit=asset.current_unit,
        location=asset.current_location,
        event_date=transfer_date,
        actor=actor,
    )
    log_action(
        "Asset transferred",
        "Asset",
        asset.asset_id,
        old_state,
        snapshot(asset, ["current_status", "current_employee_id", "current_unit_id", "current_location_id"]),
        actor,
    )
    return transfer


def resign_employee(employee, exit_date=None, reason=None, actor=None):
    old_state = snapshot(employee, ["employment_status", "exit_date", "exit_reason"])
    employee.employment_status = "Resigned"
    employee.exit_date = exit_date or date.today()
    employee.exit_reason = reason
    pending_count = len(employee.current_assets)
    log_action(
        "Employee resigned",
        "Employee",
        employee.employee_id,
        old_state,
        snapshot(employee, ["employment_status", "exit_date", "exit_reason"]),
        actor,
    )
    notify_permission(
        "employees.manage",
        "Employee resignation",
        f"{employee.full_name} resigned with {pending_count} pending asset return(s).",
        "warning",
        f"/employees/{employee.id}",
    )
    return pending_count


def transfer_employee(
    employee,
    new_department=None,
    new_designation=None,
    new_unit=None,
    new_location=None,
    transfer_date=None,
    assets_move_with_employee=True,
    remarks=None,
    actor=None,
):
    transfer_date = transfer_date or date.today()
    transfer = EmployeeTransfer(
        employee=employee,
        previous_department=employee.department,
        new_department=new_department,
        previous_designation=employee.designation,
        new_designation=new_designation,
        previous_unit=employee.unit,
        new_unit=new_unit,
        previous_location=employee.location,
        new_location=new_location,
        transfer_date=transfer_date,
        assets_move_with_employee=assets_move_with_employee,
        remarks=remarks,
        created_by_id=actor_id(actor),
    )
    old_state = snapshot(employee, ["department_id", "designation", "unit_id", "location_id", "employment_status"])
    employee.department = new_department or employee.department
    employee.designation = new_designation or employee.designation
    employee.unit = new_unit or employee.unit
    employee.location = new_location or employee.location
    employee.employment_status = "Transferred"
    db.session.add(transfer)
    if assets_move_with_employee:
        for asset in list(employee.current_assets):
            transfer_asset(
                asset,
                new_employee=employee,
                new_unit=employee.unit,
                new_location=employee.location,
                transfer_date=transfer_date,
                reason="Employee transfer",
                requested_by=actor,
                approved_by=actor,
                remarks=remarks,
                actor=actor,
            )
    log_action(
        "Employee transferred",
        "Employee",
        employee.employee_id,
        old_state,
        snapshot(employee, ["department_id", "designation", "unit_id", "location_id", "employment_status"]),
        actor,
    )
    return transfer


def start_maintenance(asset, issue, reported_date=None, vendor=None, engineer=None, remarks=None, actor=None, **kwargs):
    lock_asset(asset)
    if asset.current_status in {"Retired", "Disposed", "Lost"} or MaintenanceRecord.query.filter_by(asset_id=asset.id, status="Open").first():
        raise BusinessRuleError("Asset unavailable or already under repair.")
    if kwargs.get("repair_cost") is not None and kwargs["repair_cost"] < 0:
        raise BusinessRuleError("Negative repair cost.")
    old_state = snapshot(asset, ["current_status", "current_employee_id"])
    record = MaintenanceRecord(
        asset=asset,
        issue=issue,
        reported_date=reported_date or date.today(),
        vendor=vendor,
        engineer=engineer,
        remarks=remarks,
        sent_to_vendor=kwargs.get("sent_to_vendor", False),
        repair_start=kwargs.get("repair_start") or date.today(),
        repair_cost=kwargs.get("repair_cost"),
        warranty_claim=kwargs.get("warranty_claim", False),
        status="Open",
    )
    asset.current_status = "Under Repair"
    db.session.add(record)
    add_history(
        asset,
        "Maintenance",
        "Repair started",
        issue,
        employee=asset.current_employee,
        unit=asset.current_unit,
        location=asset.current_location,
        event_date=record.reported_date,
        actor=actor,
    )
    log_action(
        "Asset repair started",
        "Asset",
        asset.asset_id,
        old_state,
        snapshot(asset, ["current_status", "current_employee_id"]),
        actor,
    )
    return record


def complete_maintenance(record, resolution, repair_end=None, repair_cost=None, actor=None):
    db.session.flush()
    db.session.refresh(record, with_for_update=True)
    if (repair_end or date.today()) < record.reported_date or (repair_cost is not None and repair_cost < 0):
        raise BusinessRuleError("Invalid repair date or cost.")
    if record.status != "Open":
        raise BusinessRuleError("Only open maintenance records can be completed.")
    old_state = snapshot(record.asset, ["current_status", "current_employee_id"])
    record.status = "Completed"
    record.resolution = resolution
    record.repair_end = repair_end or date.today()
    if repair_cost is not None:
        record.repair_cost = repair_cost
    record.asset.current_status = "Assigned" if record.asset.current_employee else "Available"
    add_history(
        record.asset,
        "Maintenance",
        "Repair completed",
        resolution,
        employee=record.asset.current_employee,
        unit=record.asset.current_unit,
        location=record.asset.current_location,
        event_date=record.repair_end,
        actor=actor,
    )
    log_action(
        "Asset repair completed",
        "Asset",
        record.asset.asset_id,
        old_state,
        snapshot(record.asset, ["current_status", "current_employee_id"]),
        actor,
    )
    notify_permission(
        "assets.manage",
        "Maintenance completed",
        f"Repair completed for {record.asset.asset_id}.",
        "success",
        f"/assets/{record.asset.id}",
    )
    return record
