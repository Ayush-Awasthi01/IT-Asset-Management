"""Business-rule tests for the asset lifecycle service.

These cover the non-negotiable rules from the specification:
  * an assigned asset cannot be re-assigned without a return/transfer
  * a return must record a condition
  * damaged returns route the asset to repair
  * resigned employees surface pending clearance
  * historical records are never destroyed
  * the full Section-38 scenario is supported end to end
"""

import pytest

from app.extensions import db
from app.models import AssetAssignment, AssetHistory, AuditLog, MaintenanceRecord
from app.services.lifecycle import (
    BusinessRuleError,
    assign_asset,
    complete_maintenance,
    return_asset,
    resign_employee,
    start_maintenance,
    transfer_asset,
)


def test_assign_makes_asset_assigned(app, get_asset, get_employee):
    asset, emp = get_asset("AST001"), get_employee("EMP001")
    assign_asset(asset, emp)
    db.session.commit()

    assert asset.current_status == "Assigned"
    assert asset.current_employee_id == emp.id
    assert asset in emp.current_assets
    assert asset.active_assignment is not None


def test_cannot_reassign_without_return(app, get_asset, get_employee):
    asset = get_asset("AST001")
    assign_asset(asset, get_employee("EMP001"))
    db.session.commit()

    with pytest.raises(BusinessRuleError):
        assign_asset(asset, get_employee("EMP002"))


def test_return_requires_condition(app, get_asset, get_employee):
    asset = get_asset("AST001")
    assign_asset(asset, get_employee("EMP001"))
    db.session.commit()

    with pytest.raises(BusinessRuleError):
        return_asset(asset, condition=None)


def test_good_return_makes_available(app, get_asset, get_employee):
    asset = get_asset("AST001")
    assign_asset(asset, get_employee("EMP001"))
    db.session.commit()

    return_asset(asset, condition="Good")
    db.session.commit()

    assert asset.current_status == "Available"
    assert asset.current_employee_id is None
    assert asset.active_assignment is None


def test_damaged_return_routes_to_repair(app, get_asset, get_employee):
    asset = get_asset("AST001")
    assign_asset(asset, get_employee("EMP001"))
    db.session.commit()

    return_asset(asset, condition="Damaged", damage_description="Cracked screen")
    db.session.commit()

    assert asset.current_status == "Under Repair"


def test_cannot_return_unassigned_asset(app, get_asset):
    asset = get_asset("AST002")  # untouched -> Available
    with pytest.raises(BusinessRuleError):
        return_asset(asset, condition="Good")


def test_transfer_requires_reason(app, get_asset, get_employee):
    asset = get_asset("AST001")
    assign_asset(asset, get_employee("EMP001"))
    db.session.commit()

    with pytest.raises(BusinessRuleError):
        transfer_asset(asset, new_employee=get_employee("EMP002"), reason=None)


def test_transfer_moves_asset_to_new_holder(app, get_asset, get_employee):
    asset = get_asset("AST001")
    rahul, mohit = get_employee("EMP001"), get_employee("EMP002")
    assign_asset(asset, rahul)
    db.session.commit()

    transfer_asset(asset, new_employee=mohit, reason="Team change")
    db.session.commit()

    assert asset.current_employee_id == mohit.id
    assert asset.current_status == "Assigned"
    # the previous assignment is closed, a new active one exists
    active = [a for a in asset.assignments if a.active]
    assert len(active) == 1
    assert active[0].employee_id == mohit.id


def test_resignation_reports_pending_clearance(app, get_asset, get_employee):
    asset, emp = get_asset("AST001"), get_employee("EMP001")
    assign_asset(asset, emp)
    db.session.commit()

    pending = resign_employee(emp)
    db.session.commit()

    assert pending == 1
    assert emp.employment_status == "Resigned"
    assert emp.clearance_status == "Pending"


def test_clearance_completes_after_return(app, get_asset, get_employee):
    asset, emp = get_asset("AST001"), get_employee("EMP001")
    assign_asset(asset, emp)
    db.session.commit()
    resign_employee(emp)
    db.session.commit()

    return_asset(asset, condition="Good", employee=emp)
    db.session.commit()

    assert emp.clearance_status == "Completed"


def test_cannot_assign_to_resigned_employee(app, get_asset, get_employee):
    emp = get_employee("EMP001")
    resign_employee(emp)
    db.session.commit()

    with pytest.raises(BusinessRuleError):
        assign_asset(get_asset("AST001"), emp)


def test_maintenance_cycle(app, get_asset):
    asset = get_asset("AST007")
    record = start_maintenance(asset, issue="Won't boot")
    db.session.commit()
    assert asset.current_status == "Under Repair"

    complete_maintenance(record, resolution="Replaced RAM")
    db.session.commit()
    assert asset.current_status == "Available"
    assert record.status == "Completed"


def test_history_is_preserved_across_lifecycle(app, get_asset, get_employee):
    """Historical assignment rows must survive returns and resignations."""
    asset, emp = get_asset("AST001"), get_employee("EMP001")
    assign_asset(asset, emp)
    db.session.commit()
    return_asset(asset, condition="Good")
    db.session.commit()
    resign_employee(emp)
    db.session.commit()

    # the assignment row is retained (closed, not deleted)
    rows = AssetAssignment.query.filter_by(asset_id=asset.id).all()
    assert len(rows) == 1
    assert rows[0].active is False
    # history entries accumulate and are never removed
    assert AssetHistory.query.filter_by(asset_id=asset.id).count() >= 2


def test_section_38_full_scenario(app, get_asset, get_employee):
    """Rahul -> resign -> return -> Mohit -> transfer to Neha -> return
    damaged -> repair -> reassign. Mirrors the specification's worked example."""
    asset = get_asset("AST001")
    rahul = get_employee("EMP001")
    mohit = get_employee("EMP002")
    neha = get_employee("EMP003")

    # 1. Assigned to Rahul
    assign_asset(asset, rahul)
    db.session.commit()

    # 2. Rahul resigns with the asset still out
    assert resign_employee(rahul) == 1
    db.session.commit()

    # 3. Asset returned during clearance
    return_asset(asset, condition="Good", employee=rahul)
    db.session.commit()
    assert asset.current_status == "Available"
    assert rahul.clearance_status == "Completed"

    # 4. Assigned to Mohit
    assign_asset(asset, mohit)
    db.session.commit()

    # 5. Transferred to Neha
    transfer_asset(asset, new_employee=neha, reason="Project reassignment")
    db.session.commit()
    assert asset.current_employee_id == neha.id

    # 6. Returned damaged -> repair
    return_asset(asset, condition="Damaged", employee=neha)
    db.session.commit()
    assert asset.current_status == "Under Repair"

    # 7. Maintenance opened and completed
    record = MaintenanceRecord.query.filter_by(asset_id=asset.id).first()
    if record is None:
        record = start_maintenance(asset, issue="Post-return inspection")
        db.session.commit()
    complete_maintenance(record, resolution="Screen replaced")
    db.session.commit()
    assert asset.current_status == "Available"

    # 8. Reassigned to Mohit again
    assign_asset(asset, mohit)
    db.session.commit()
    assert asset.current_employee_id == mohit.id

    # The complete history survived every step.
    events = [h.event_type for h in asset.history_entries]
    assert events.count("Assignment") == 3
    assert events.count("Return") == 2
    assert events.count("Transfer") == 1
    assert "Maintenance" in events
    # Every important operation left an audit-log entry.
    assert AuditLog.query.filter_by(entity_type="Asset").count() >= 6
