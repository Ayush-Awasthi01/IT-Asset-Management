"""HTTP-level smoke and integration tests for the main pages and flows."""

from app.extensions import db
from app.models import Asset, AssetCategory, Employee, Location, Unit


AUTH_PAGES = [
    "/dashboard/",
    "/employees/",
    "/assets/",
    "/assignments",
    "/returns",
    "/transfers",
    "/maintenance",
    "/reports/",
    "/admin/users",
    "/admin/roles",
    "/admin/audit-logs",
    "/admin/settings",
    "/admin/master-data",
    "/admin/accessories",
    "/admin/notifications",
    "/imports/",
]


def test_authenticated_pages_load(client, login):
    login()
    for url in AUTH_PAGES:
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} -> {resp.status_code}"


def _asset_payload(**overrides):
    category = AssetCategory.query.filter_by(name="Laptop").first()
    unit = Unit.query.first()
    location = Location.query.first()
    payload = {
        "asset_id": "AST900",
        "asset_tag": "TAG900",
        "serial_number": "SN-900-UNIQUE",
        "category_id": category.id,
        "asset_type": "Laptop",
        "brand": "Dell",
        "model": "Latitude 9000",
        "current_status": "Available",
        "current_unit_id": unit.id,
        "current_location_id": location.id,
        "submit": "Save",
    }
    payload.update(overrides)
    return payload


def test_create_asset_via_http(client, login):
    login()
    before = Asset.query.count()
    resp = client.post("/assets/create", data=_asset_payload(), follow_redirects=True)
    assert resp.status_code == 200
    assert Asset.query.count() == before + 1
    assert Asset.query.filter_by(asset_id="AST900").first() is not None


def test_duplicate_serial_is_rejected_via_http(client, login):
    login()
    before = Asset.query.count()
    # DL123456789 already belongs to AST001
    resp = client.post(
        "/assets/create",
        data=_asset_payload(asset_id="AST901", asset_tag="TAG901", serial_number="DL123456789"),
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert Asset.query.count() == before  # nothing created
    assert Asset.query.filter_by(asset_id="AST901").first() is None


def test_soft_deleted_asset_detail_404(client, login):
    asset = Asset.query.filter_by(asset_id="AST005").one()
    asset.is_deleted = True
    db.session.commit()
    login()
    resp = client.get(f"/assets/{asset.id}")
    assert resp.status_code == 404


def test_employee_detail_shows_clearance(client, login, get_asset, get_employee):
    from app.services.lifecycle import assign_asset

    asset, emp = get_asset("AST001"), get_employee("EMP001")
    assign_asset(asset, emp)
    db.session.commit()
    login()
    resp = client.get(f"/employees/{emp.id}")
    assert resp.status_code == 200
    assert emp.full_name.encode() in resp.data


def test_report_exports_generate_files(client, login):
    login()
    checks = [
        ("/reports/export/xlsx?report_type=assets", b"PK"),          # xlsx = zip
        ("/reports/export/xlsx?report_type=employees", b"PK"),
        ("/reports/export/pdf?report_type=assets", b"%PDF"),
        ("/reports/export/csv?report_type=assets", b","),
    ]
    for url, marker in checks:
        resp = client.get(url)
        assert resp.status_code == 200, url
        assert resp.data[:4].startswith(marker[:4]) or marker in resp.data[:64], url


def test_asset_qr_png_renders(client, login, get_asset):
    login()
    asset = get_asset("AST001")
    resp = client.get(f"/assets/{asset.id}/qr.png")
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"
