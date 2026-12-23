"""Shared pytest fixtures.

Each test gets a freshly created in-memory SQLite database seeded with the
default roles, permissions, master data, employees, and assets produced by
``seed_defaults``. Because every ``create_app`` call builds its own engine
bound to a new ``:memory:`` database (held open by a ``StaticPool``), tests
are fully isolated without touching the developer's real database.
"""

import os

import pytest

os.environ.setdefault("FLASK_ENV", "testing")

from app import create_app
from app.cli import seed_defaults
from app.extensions import db
from app.models import Asset, Employee, Role, User
from config import TestingConfig

ADMIN_PW = "test-admin-password"
USER_PW = "user-password-123"


@pytest.fixture
def app():
    application = create_app(TestingConfig)
    with application.app_context():
        db.create_all()
        # Pristine base data: every asset Available, every employee Active.
        seed_defaults(admin_password=ADMIN_PW, with_demo=False)
        db.session.commit()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def demo_app():
    """App seeded WITH the Section-38 demo scenario, for verifying the shipped seed."""
    application = create_app(TestingConfig)
    with application.app_context():
        db.create_all()
        seed_defaults(admin_password=ADMIN_PW, with_demo=True)
        db.session.commit()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(client):
    """Return a helper that logs the test client in as a given user."""

    def _login(username="admin", password=ADMIN_PW):
        return client.post(
            "/login",
            data={"username": username, "password": password},
            follow_redirects=True,
        )

    return _login


@pytest.fixture
def make_user(app):
    """Factory creating a user bound to a named role (for RBAC tests)."""

    def _make(username, role_name, password=USER_PW):
        role = Role.query.filter_by(name=role_name).first()
        assert role is not None, f"role {role_name} was not seeded"
        user = User(
            username=username,
            email=f"{username}@example.com",
            full_name=username.replace("_", " ").title(),
            role=role,
            active=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    return _make


@pytest.fixture
def get_asset():
    def _get(asset_id="AST001"):
        return Asset.query.filter_by(asset_id=asset_id).one()

    return _get


@pytest.fixture
def get_employee():
    def _get(employee_id="EMP001"):
        return Employee.query.filter_by(employee_id=employee_id).one()

    return _get
