from io import BytesIO
from PIL import Image
import pytest
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import BadRequest
from app.extensions import db
from app.models import Document, Unit, User
from app.utils.files import save_upload


def test_network(client, login, get_asset):
    assert client.get("/network/").status_code == 302
    login()
    a, b = get_asset(), get_asset("AST002")
    b.current_unit_id = a.current_unit_id
    db.session.commit()
    for item in (a,b):
        url = f"/network/{item.id}"
        assert client.post(url,data=dict(previous="",ip_address="2001:0db8::1")).status_code == 302
        assert item.ip_address == "2001:db8::1"
        assert client.post(url,data=dict(previous="",ip_address="")).status_code == 409
    page = client.get("/network/?mode=duplicates")
    assert page.status_code == 200 and page.data.count(b"Repeated</span>")==2
    assert b"AST001" in client.get("/network/?q=2001:db8::1").data
    client.post(url,data=dict(previous=b.ip_address,ip_address="invalid"))
    assert b.ip_address == "2001:db8::1"
    client.post(url,data=dict(previous=b.ip_address,ip_address=""))
    assert b.ip_address is None
    assert b"AST002" in client.get("/network/?mode=missing").data


def test_network_scope(client,login,make_user,get_asset):
    user = make_user("limited","Unit Manager")
    a = get_asset()
    user.unit_id = Unit.query.filter(Unit.id != a.current_unit_id).first().id
    a.ip_address = "192.0.2.15"
    db.session.commit()
    login("limited","user-password-123")
    page = client.get("/network/")
    assert page.status_code == 200 and b"192.0.2.15" not in page.data
    assert client.post(f"/network/{a.id}",data={"ip_address":""}).status_code == 403


def test_login_page(client):
    r = client.get("/login")
    assert b"workstation.png" in r.data and b"cdn.jsdelivr" not in r.data
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in r.headers
    assert client.get("/static/workstation.png").status_code == 200
    assert client.get("/static/vendor/chart.umd.js").status_code == 200


def test_revoke(client,login):
    login()
    user = User.query.filter_by(username="admin").one()
    previous = user.get_id()
    client.post("/logout")
    assert user.get_id() != previous
    from flask import current_app
    assert current_app.login_manager._user_callback(previous) is None


def test_counter_and_api(client,login,get_asset):
    login()
    assert client.put(f"/api/assets/{get_asset().id}",json={"role":"other"}).status_code==400
    assert client.get("/network/?q="+"x"*300).status_code==400
    client.post("/logout")
    from app.limits import Limit
    for item in Limit.query.all():
        item.hits = 60
    db.session.commit()
    assert client.post("/login",data=dict(username="admin",password="wrong")).status_code==429


def test_photo_validation(app):
    with pytest.raises(BadRequest):
        save_upload(FileStorage(stream=BytesIO(b"fake"),filename="photo.png"))
    stream = BytesIO()
    Image.new("RGB",(3,3)).save(stream, format="PNG")
    stream.write(b"trailing test data")
    stream.seek(0)
    path = save_upload(FileStorage(stream=stream,filename="photo.png"))
    db.session.flush()
    assert b"trailing test data" not in db.session.get(Document,path).content
