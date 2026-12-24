import pyotp
from datetime import date, timedelta
from app.extensions import db
from app.models import User, Role, AssetAssignment, SystemSetting
from app.operations.models import Device, Profile, License, Installation, Ticket, Proposal, Observation, Receipt, Segment
from app.operations.identity import cipher
from app.operations.intelligence import reminders
from app.services.lifecycle import assign_asset


def test_pages(client,login):
    paths="assistant insights security portal tickets orders licenses subnets audits floor unread".split()
    for path in paths:
        assert client.get("/ops/"+path).status_code==302
    login()
    for path in paths:
        assert client.get("/ops/"+path).status_code==200,path
    assert client.get("/ops/sso/missing").status_code==404


def test_mfa(client,login):
    login()
    cred=dict(password="test-admin-password")
    assert client.post("/ops/security",data=dict(**cred,action="setup")).status_code==302
    assert b"data:image/png" in client.get("/ops/security").data
    p=Profile.query.one()
    code=pyotp.TOTP(cipher().decrypt(p.pending.encode()).decode()).now()
    client.post("/ops/security",data=dict(**cred,action="enable",code=code))
    assert p.factor and not p.pending
    assert login().request.path=="/ops/challenge"
    assert b"Invalid or already used" in client.post("/ops/challenge",data=dict(code=code)).data
    assert client.get("/dashboard/").status_code==302
    p.last_step-=1
    db.session.commit()
    assert client.post("/ops/challenge",data=dict(code=code)).status_code==302
    assert client.get("/dashboard/").status_code==200


def test_licenses_and_network(client,login,get_asset):
    login()
    a=get_asset()
    url="/ops/licenses"
    args=dict(action="create",product="Editor",seats="1",expires="2099-05-01",annual_cost="299")
    for invalid in ["0","-1","1.5"]:
        assert client.post(url,data=dict(args,seats=invalid)).status_code==400
    assert client.post(url,data=args).status_code==302
    key=License.query.one().id
    assert client.post(url,data=dict(action="install",license=key,asset=a.id)).status_code==302
    assert client.post(url,data=dict(action="install",license=key,asset=get_asset("AST002").id)).status_code==409
    assert client.get(url).status_code==200
    assert client.post(url,data=dict(action="release",license=key,installation=Installation.query.one().id)).status_code==302
    assert not Installation.query.count()
    network=dict(action="create",unit=a.current_unit_id,cidr="192.0.2.0/24",vlan=12,start="192.0.2.2",end="192.0.2.50")
    assert client.post("/ops/subnets",data=dict(network,end="198.51.100.1")).status_code==400
    assert client.post("/ops/subnets",data=network).status_code==302
    assert client.post("/ops/subnets",data=network).status_code==409
    assert Segment.query.count()==1
    assert client.get("/ops/subnets").status_code==200


def test_approval(client,login,make_user,get_asset,get_employee):
    reviewer=make_user("reviewer","IT Admin")
    login()
    url="/ops/orders"
    assert client.post(url,data=dict(action="vendor",name="Example",contact="Example team")).status_code==302
    args=dict(action="submit",kind="Purchase",reason="Screens",vendor=1,quantity=2,price="10.15",quote="Q23",expected="2099-05-01")
    assert client.post(url,data=dict(args,price="-1")).status_code==400
    assert client.post(url,data=args).status_code==302
    first=Proposal.query.one()
    assert str(first.total)=="20.30"
    approve=dict(action="approve",proposal=first.id,decision="Reviewed")
    assert client.post(url,data=approve).status_code==403
    a=get_asset()
    e=get_employee()
    db.session.add(SystemSetting(key="require_approval",value="true"))
    db.session.commit()
    assert client.post("/api/assignments",json=dict(asset_id=a.id,employee_id=e.id)).status_code==403
    assert client.post(url,data=dict(action="submit",kind="Allocation",asset=a.id,employee=e.id,reason="Work")).status_code==302
    client.post("/logout")
    login("reviewer","user-password-123")
    assert client.post(url,data=approve).status_code==302
    assert client.post(url,data=approve).status_code==409
    assert client.post(url,data=dict(action="receive",proposal=first.id,invoice="INV-23")).status_code==302
    assert client.post(url,data=dict(approve,proposal=Proposal.query.filter_by(kind="Allocation").one().id)).status_code==302
    assert a.current_employee_id==e.id
    assert client.get(url).status_code==200


def test_audit(client,login,get_asset):
    login()
    a=get_asset()
    url="/ops/audits"
    assert client.post(url,data=dict(action="start",unit=a.current_unit_id)).status_code==302
    item=Observation.query.filter_by(asset_id=a.id).one()
    args=dict(run=item.inspection_id,action="scan",code="https://example.test/assets/"+str(a.id))
    assert client.post(url,data=args).status_code==302
    assert item.seen
    assert client.post(url,data=args).status_code==409
    assert client.post(url,data=dict(action="close",run=args["run"])).status_code==302
    assert client.post(url,data=args).status_code==409
    assert client.get(url).status_code==200


def test_self_service(client,login,make_user,get_asset,get_employee):
    db.session.add(Role(name="Employee"))
    db.session.commit()
    user=make_user("employee","Employee")
    e=get_employee()
    a=get_asset()
    assign_asset(a,e)
    db.session.add(Profile(user_id=user.id,employee_id=e.id))
    db.session.commit()
    assert login("employee","user-password-123").request.path=="/ops/portal"
    assert client.get("/api/assets").status_code==403
    assert client.get("/ops/insights").status_code==403
    assert client.post("/ops/portal",data=dict(action="ack",assignment=a.active_assignment.id)).status_code==302
    assert Receipt.query.count()==1
    args=dict(action="open",title="Flicker",details="Screen",priority="High",asset=a.id)
    assert client.post("/ops/tickets",data=dict(args,asset=get_asset("AST002").id)).status_code==400
    assert client.post("/ops/tickets",data=args).status_code==302
    ticket=Ticket.query.one()
    assert ticket.owner_id==user.id
    assert client.post("/ops/tickets",data=dict(action="resolve",ticket=ticket.id,resolution="Done")).status_code==403
    client.post("/logout")
    login()
    assert client.post("/ops/tickets",data=dict(action="assign",ticket=ticket.id,technician=User.query.filter_by(username="admin").first().id)).status_code==302
    assert client.post("/ops/tickets",data=dict(action="resolve",ticket=ticket.id,resolution="Cable")).status_code==302
    assert ticket.resolved


def test_insights(client,login,get_asset,monkeypatch):
    monkeypatch.delenv("LOCAL_ASSISTANT",raising=False)
    login()
    a=get_asset()
    a.warranty_end_date=date.today()+timedelta(days=1)
    db.session.commit()
    assert b"AST001" in client.post("/ops/assistant",data={"question":"Upcoming warranty dates"}).data
    assert reminders()>=1
    assert reminders()==0
    assert client.get("/ops/insights").status_code==200


def test_device_and_seals(client,login,app):
    login()
    result=app.test_cli_runner().invoke(args=["verify-audit"])
    assert result.exit_code==0 and "Unsealed records: 0" in result.output
    device=Device.query.one()
    assert client.post("/ops/security",data=dict(action="revoke",device=device.id,password="test-admin-password")).status_code==302
    assert client.get("/assets/").status_code==302


def test_employee_cannot_read_others(client,login,make_user,get_employee):
    db.session.add(Role(name="Employee"))
    db.session.commit()
    user=make_user("personal","Employee")
    db.session.add(Profile(user_id=user.id,employee_id=get_employee().id))
    db.session.commit()
    login()
    client.post("/ops/tickets",data=dict(action="open",title="Private ticket",details="Sensitive",priority="Normal"))
    client.post("/logout")
    login("personal","user-password-123")
    assert b"Private ticket" not in client.get("/ops/tickets").data
    for path in ("licenses","orders","audits","subnets","assistant","floor"):
        assert client.get("/ops/"+path).status_code==403


def test_alerts_and_photo(client,login,get_asset):
    from io import BytesIO
    from PIL import Image
    login()
    a=get_asset()
    image=BytesIO()
    Image.new("RGB",(8,8)).save(image,format="PNG")
    image.seek(0)
    assert client.post(f"/ops/coverage/{a.id}",data={"policy":"Example","expiry":"2099-05-01","photo":(image,"asset.png")}).status_code==302
    assert client.get(f"/ops/photo/{a.id}").mimetype=="image/png"
    assert b"Example" in client.get(f"/assets/{a.id}").data
