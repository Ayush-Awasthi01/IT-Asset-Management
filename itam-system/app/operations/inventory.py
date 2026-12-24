from datetime import datetime,date
from ipaddress import ip_network, ip_address
from urllib.parse import urlsplit
from io import BytesIO

from flask import abort, render_template, request, send_file, redirect, url_for,flash
from flask_login import current_user
from app.models import Asset, Employee, Unit, Document
from app.utils.files import save_upload
from app.services.audit import log_action
from app.utils.decorators import permissions_any
from . import bp, db, field, number, money, day, require_operator, finish, locked
from .models import Segment, License, Installation, Inspection, Observation, Coverage


def assets():
    return Asset.query.filter_by(is_deleted=False).order_by(Asset.asset_id).all()


@bp.route("/licenses",methods=["GET","POST"])
def licenses():
    require_operator()
    if request.method=="POST":
        action=field("action")
        if action=="create":
            return finish(License(product=field("product"),seats=number("seats",1000000),expires=day("expires"),
                                  annual_cost=money("annual_cost")),"License added","licenses")
        row=locked(License,number("license"))
        if action=="renew":
            expires=day("expires")
            if expires<=row.expires:
                abort(400,"The renewal must extend the license.")
            row.expires=expires
            row.annual_cost=money("annual_cost")
            return finish(row,"Subscription renewed","licenses")
        if action=="install":
            asset=Asset.query.filter_by(id=number("asset"),is_deleted=False).first_or_404()
            if row.expires<date.today() or len(row.installations)>=row.seats or asset.current_status in {"Disposed","Retired","Lost"}:
                abort(409,"Check available seats, license expiry and asset status.")
            return finish(Installation(asset_id=asset.id,license_id=row.id),"Seat allocated","licenses")
        if action=="release":
            installation=Installation.query.filter_by(license_id=row.id,id=number("installation")).first_or_404()
            db.session.delete(installation)
            return finish(row,"Seat released","licenses")
        abort(400)
    return render_template("ops/licenses.html",rows=License.query.all(),assets=assets(),today=date.today())


@bp.route("/subnets",methods=["GET","POST"])
def subnets():
    require_operator()
    if request.method=="POST":
        if field("action")=="delete":
            row=locked(Segment,number("segment"))
            log_action("Subnet removed","Segment",row.id)
            db.session.delete(row)
            db.session.commit()
            return redirect(url_for("ops.subnets"))
        unit=locked(Unit,number("unit"))
        if unit.is_deleted:
            abort(400)
        try:
            network=ip_network(field("cidr",50))
            start,end=field("start",45,False),field("end",45,False)
            if start or end:
                first,last=ip_address(start),ip_address(end)
                if first not in network or last not in network or first>last or (
                        network.version==4 and network.prefixlen<31 and
                        (first==network.network_address or last==network.broadcast_address)):
                    raise ValueError
                start,end=str(first),str(last)
        except ValueError:
            abort(400,"Enter a network CIDR and an ordered DHCP range inside it.")
        for other in Segment.query.filter_by(unit_id=unit.id):
            previous=ip_network(other.cidr)
            if network.version==previous.version and network.overlaps(previous):
                abort(409,"This unit already has an overlapping network.")
        return finish(Segment(unit_id=unit.id,cidr=str(network),vlan=number("vlan",4094),
                              start=start,end=end),"Network registered","subnets")
    segments=Segment.query.all()
    summary=[]
    devices=assets()
    matched=set()
    for row in segments:
        net=ip_network(row.cidr)
        members=[]
        for a in devices:
            if a.current_unit_id!=row.unit_id or not a.ip_address:
                continue
            try:
                address=ip_address(a.ip_address)
            except ValueError:
                continue
            if address in net:
                matched.add(a.id)
                members.append((a,row.start and ip_address(row.start)<=address<=ip_address(row.end)))
        summary.append((row,members,net.num_addresses))
    return render_template("ops/subnets.html",summary=summary,units=Unit.query.filter_by(is_deleted=False).all(),
                           outside=[a for a in devices if a.ip_address and a.id not in matched])


@bp.route("/audits",methods=["GET","POST"])
def audits():
    require_operator()
    if request.method=="POST":
        action=field("action")
        if action=="start":
            unit=locked(Unit,number("unit"))
            if unit.is_deleted or Inspection.query.filter_by(unit_id=unit.id,closed=None).first():
                abort(409)
            run=Inspection(unit=unit)
            run.items=[Observation(asset=a,expected=True) for a in Asset.query.filter_by(
                current_unit_id=unit.id,is_deleted=False).filter(Asset.current_status!="Disposed")]
            return finish(run,"Audit opened","audits")
        run=locked(Inspection,number("run"))
        if action=="resolve":
            item=Observation.query.filter_by(id=number("item"),inspection_id=run.id).first_or_404()
            if item.resolution or (item.expected and item.seen):
                abort(409)
            item.resolution=field("resolution",1000)
            return finish(item,"Variance reconciled","audits")
        if run.closed:
            abort(409)
        if action=="scan":
            raw=field("code",500)
            try:
                path=urlsplit(raw).path.strip("/").split("/")
            except ValueError:
                abort(400,"Invalid asset label.")
            if len(path)==2 and path[0]=="assets" and path[1].isdecimal() and len(path[1])<=9:
                a=Asset.query.filter_by(id=int(path[1]),is_deleted=False).first_or_404()
            else:
                hits=Asset.query.filter(Asset.is_deleted.is_(False),db.or_(Asset.asset_tag==raw,Asset.asset_id==raw,
                                        Asset.serial_number==raw)).all()
                if len(hits)!=1:
                    abort(400,"No unique asset matches this scan.")
                a=hits[0]
            item=Observation.query.filter_by(inspection_id=run.id,asset_id=a.id).first()
            if item and item.seen:
                abort(409,"Already counted in this audit.")
            item=item or Observation(asset=a,inspection=run,expected=False)
            item.seen=datetime.utcnow()
            item.observer_id=current_user.id
            return finish(item,"Asset counted","audits")
        if action=="close":
            run.closed=datetime.utcnow()
            return finish(run,"Audit closed","audits")
        abort(400)
    return render_template("ops/audits.html",runs=Inspection.query.order_by(Inspection.id.desc()).all(),
                           units=Unit.query.filter_by(is_deleted=False).all())


@bp.post("/coverage/<int:key>")
def coverage(key):
    require_operator()
    a=locked(Asset,key)
    if a.is_deleted:
        abort(404)
    row=Coverage.query.filter_by(asset_id=a.id).first() or Coverage(asset_id=a.id)
    if request.form.get("policy"):
        row.policy=field("policy",120)
        row.expiry=day("expiry")
    photo=save_upload(request.files.get("photo"),"equipment")
    if photo:
        if row.photo:
            db.session.delete(db.session.get(Document,row.photo))
        row.photo=photo
    if not row.photo and not row.policy:
        abort(400)
    db.session.add(row)
    log_action("Coverage or photo updated","Asset",a.id)
    db.session.commit()
    return redirect(url_for("assets.detail",asset_id=a.id))


@bp.get("/photo/<int:key>")
@permissions_any("assets.view","assets.manage")
def photo(key):
    Asset.query.filter_by(id=key,is_deleted=False).first_or_404()
    row=Coverage.query.filter_by(asset_id=key).first_or_404()
    if not row.photo:
        abort(404)
    data=db.session.get(Document,row.photo)
    return send_file(BytesIO(data.content),mimetype="image/png" if row.photo.endswith(".png") else "image/jpeg")


@bp.get("/floor")
@permissions_any("assets.view","assets.manage")
def floor():
    groups={}
    for a in assets():
        location=a.current_location
        label=location.display_name() if location else "No location"
        groups.setdefault(label,[]).append(a)
    return render_template("ops/floor.html",groups=groups)
