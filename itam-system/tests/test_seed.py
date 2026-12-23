"""Validates the shipped seed data and its Section-38 demo scenario."""

from app.models import Asset, AssetCategory, Employee, Role, User


def test_base_counts(demo_app):
    assert Role.query.count() == 5
    assert Employee.query.count() == 10
    assert Asset.query.count() == 20
    assert AssetCategory.query.count() == 17
    assert User.query.filter_by(username="admin").count() == 1


def test_demo_scenario_end_state(demo_app):
    """After seeding, the Section-38 laptop (AST001) has passed through the
    full lifecycle and ends assigned to Neha (EMP003)."""
    laptop = Asset.query.filter_by(asset_id="AST001").one()
    neha = Employee.query.filter_by(employee_id="EMP003").one()

    assert laptop.current_status == "Assigned"
    assert laptop.current_employee_id == neha.id

    events = [h.event_type for h in laptop.history_entries]
    assert events.count("Assignment") >= 3
    assert events.count("Return") >= 2
    assert "Transfer" in events
    assert "Maintenance" in events


def test_demo_marks_resignation(demo_app):
    rahul = Employee.query.filter_by(employee_id="EMP001").one()
    assert rahul.employment_status == "Resigned"
