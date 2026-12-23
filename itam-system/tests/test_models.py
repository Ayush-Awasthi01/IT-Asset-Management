"""Model-level guarantees: unique identifiers, soft deletion, audit logging."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Asset, AssetCategory, AuditLog, Employee
from app.services.audit import log_action, snapshot


@pytest.mark.parametrize(
    "field, value",
    [
        ("asset_id", "AST001"),
        ("asset_tag", "TAG001"),
        ("serial_number", "DL123456789"),
    ],
)
def test_asset_identifiers_are_unique(app, field, value):
    category = AssetCategory.query.first()
    kwargs = dict(
        asset_id="NEW-ID",
        asset_tag="NEW-TAG",
        serial_number="NEW-SERIAL",
        category_id=category.id,
    )
    kwargs[field] = value  # collide on exactly one identifier
    db.session.add(Asset(**kwargs))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_employee_id_is_unique(app):
    dup = Employee(
        employee_id="EMP001",  # already seeded
        first_name="Dup",
        last_name="Licate",
        full_name="Dup Licate",
        email="unique.address@example.com",
    )
    db.session.add(dup)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_employee_email_is_unique(app):
    dup = Employee(
        employee_id="EMP999",
        first_name="Dup",
        last_name="Licate",
        full_name="Dup Licate",
        email="rahul.sharma@example.com",  # already seeded
    )
    db.session.add(dup)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_soft_delete_hides_from_filtered_queries(app):
    asset = Asset.query.filter_by(asset_id="AST010").one()
    asset.is_deleted = True
    db.session.commit()

    visible = Asset.query.filter_by(is_deleted=False).all()
    assert asset not in visible
    # the row itself is retained, not physically removed
    assert Asset.query.filter_by(asset_id="AST010").one() is asset


def test_log_action_persists_audit_entry(app):
    asset = Asset.query.first()
    before = AuditLog.query.count()
    old = snapshot(asset, ["current_status"])
    asset.current_status = "Retired"
    log_action(
        "Asset retired",
        "Asset",
        asset.asset_id,
        old_value=old,
        new_value=snapshot(asset, ["current_status"]),
        user=None,
    )
    db.session.commit()

    assert AuditLog.query.count() == before + 1
    entry = AuditLog.query.order_by(AuditLog.id.desc()).first()
    assert entry.action == "Asset retired"
    assert entry.entity_type == "Asset"
