"""Role-based access control tests.

Verifies both the permission model and its enforcement at the HTTP layer,
using the seeded roles:
  * Viewer      -> read-only (no assets.manage / employees.manage)
  * HR          -> manages employees, not assets
  * IT Admin    -> manages assets, not users
  * Super Admin -> everything
"""


def test_permission_matrix(app, make_user):
    from app.models import Role

    viewer = Role.query.filter_by(name="Viewer").first()
    hr = Role.query.filter_by(name="HR").first()
    it = Role.query.filter_by(name="IT Admin").first()
    admin = Role.query.filter_by(name="Super Admin").first()

    assert viewer.has_permission("assets.view")
    assert not viewer.has_permission("assets.manage")
    assert not viewer.has_permission("employees.manage")

    assert hr.has_permission("employees.manage")
    assert not hr.has_permission("assets.manage")

    assert it.has_permission("assets.manage")
    assert not it.has_permission("users.manage")

    assert admin.has_permission("users.manage")
    assert admin.has_permission("settings.manage")


def test_viewer_cannot_open_asset_create(client, login, make_user):
    make_user("viewer_user", "Viewer")
    login(username="viewer_user", password="user-password-123")
    resp = client.get("/assets/create")
    assert resp.status_code == 403


def test_viewer_can_list_assets(client, login, make_user):
    make_user("viewer_user", "Viewer")
    login(username="viewer_user", password="user-password-123")
    resp = client.get("/assets/")
    assert resp.status_code == 200


def test_hr_cannot_manage_assets(client, login, make_user):
    make_user("hr_user", "HR")
    login(username="hr_user", password="user-password-123")
    assert client.get("/assets/create").status_code == 403
    # but HR can create employees
    assert client.get("/employees/create").status_code == 200


def test_it_admin_cannot_manage_users(client, login, make_user):
    make_user("it_user", "IT Admin")
    login(username="it_user", password="user-password-123")
    resp = client.get("/admin/users")
    assert resp.status_code == 403


def test_super_admin_reaches_everything(client, login):
    login()  # admin / Super Admin
    for url in ("/assets/create", "/employees/create", "/admin/users", "/admin/settings"):
        assert client.get(url).status_code == 200, url
