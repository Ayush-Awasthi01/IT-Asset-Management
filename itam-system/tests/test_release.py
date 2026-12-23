from io import BytesIO
import pytest
from openpyxl import load_workbook
from app.extensions import db
from app.models import Asset, Employee, Unit
from app.services.imports import template_workbook, import_workbook
from app.services.lifecycle import assign_asset, transfer_asset, start_maintenance, BusinessRuleError


def test_unit_scope(client, login, make_user):
    manager = make_user("manager", "Unit Manager")
    unit = Unit.query.first()
    manager.unit_id = unit.id
    item = Asset.query.first()
    item.current_unit_id = Unit.query.filter(Unit.id != unit.id).first().id
    db.session.commit()
    url = "/api/assets/" + str(item.id)
    assert login("manager", "user-password-123").status_code == 200
    assert client.get(url).status_code == 404
    for path in ["/api/assets", "/reports/export/csv", "/assets/", "/dashboard/search?q=AST"]:
        r = client.get(path)
        assert r.status_code == 200
        assert b"AST001" not in r.data


def test_session_guard(client, login, app):
    login()
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.delete("/api/assets/1").status_code == 400
    token = client.get("/api/csrf").json["csrf_token"]
    assert client.put("/api/assets/1", json={"brand":"Updated"}, headers={"X-CSRFToken":token}).status_code == 200


def test_assignment_guards(client, login, get_asset, get_employee):
    login()
    a = get_asset()
    transfer_asset(a, new_employee=get_employee(), reason="Issued")
    db.session.commit()
    assert a.active_assignment
    assert client.delete(f"/api/assets/{a.id}").status_code == 409
    assert client.put(f"/api/assets/{a.id}", json={"current_status":"Available"}).status_code == 400
    b = get_asset("AST002")
    start_maintenance(b,"Bad fan")
    with pytest.raises(BusinessRuleError):
        assign_asset(b,get_employee())
    with pytest.raises(BusinessRuleError):
        start_maintenance(b,"Duplicate")


def test_pending_and_transactions(client, login, get_asset, get_employee):
    login()
    a, e = get_asset(), get_employee()
    assign_asset(a,e)
    db.session.commit()
    path = "/reports/export/csv?report_type=pending_clearance"
    assert b"EMP001" not in client.get(path).data
    e.employment_status = "Resigned"
    db.session.commit()
    assert b"EMP001" in client.get(path).data
    for kind in ["history", "assignments", "maintenance", "returns", "transfers"]:
        rows = client.get("/reports/export/csv?report_type=" + kind)
        assert b"Record,Asset ID" in rows.data
        assert b"AST002" not in rows.data
    assert b"AST001" in client.get("/reports/export/csv?report_type=assignments").data


def test_import_atomicity(app):
    file = load_workbook(template_workbook("assets"))
    for state in ["Available","Assigned"]:
        file.active.append([state,state,state,"Laptop","","",state])
    stream = BytesIO()
    file.save(stream)
    assert import_workbook("assets",stream)["failed"]
    assert not Asset.query.filter_by(asset_id="Available").first()
    file.active.delete_rows(3)
    stream = BytesIO()
    file.save(stream)
    assert import_workbook("assets",stream)["successful"] == 1
    db.session.remove()
    assert Asset.query.filter_by(asset_id="Available").first()


def test_rotation(client, login, make_user):
    u = make_user("rotate","Viewer")
    u.must_change_password = True
    db.session.commit()
    assert b"temporary password" in login("rotate","user-password-123").data
    assert client.get("/api/assets").location.endswith("/password")
    new = "my-other-password-987"
    client.post("/password", data=dict(current="user-password-123",new=new,repeat=new))
    assert b"Dashboard" in login("rotate",new).data


def test_dashboard_filter_ends_with_request(client, login, get_asset):
    login()
    item = get_asset()
    unit = Unit.query.filter(Unit.id != item.current_unit_id).first()
    assert client.get(f"/dashboard/?unit={unit.id}").status_code == 200
    assert client.get(f"/assets/{item.id}").status_code == 200
    assert client.get(f"/assignments/create?asset_id={item.id}").status_code == 200


def test_unit_manager_cannot_override_unit(client,login,make_user,get_asset):
    manager = make_user("restricted","Unit Manager")
    item = get_asset()
    manager.unit_id = Unit.query.filter(Unit.id != item.current_unit_id).first().id
    db.session.commit()
    login("restricted","user-password-123")
    assert client.get(f"/dashboard/?unit={item.current_unit_id}").status_code == 200
    assert client.get(f"/assets/{item.id}").status_code == 404
