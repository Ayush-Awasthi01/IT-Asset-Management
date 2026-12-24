from datetime import datetime, timedelta, date
from decimal import Decimal
from flask import abort, render_template, request, redirect, url_for
from flask_login import current_user
from app.models import Asset, AssetAssignment, Employee, User, Role, SystemSetting
from app.services.lifecycle import assign_asset, transfer_asset, add_history, lock_asset
from app.services.notifications import notify_permission, notify_user
from . import bp, db, field, number, money, day, operator, require_operator, finish, locked
from .models import Ticket, Vendor, Proposal, Receipt, Profile
from .identity import profile


def own_assignments():
    p = profile(current_user.id)
    if not p or not p.employee or p.employee.is_deleted:
        return []
    return AssetAssignment.query.filter_by(active=True,employee_id=p.employee_id).all()


@bp.route("/portal",methods=["GET","POST"])
def portal():
    assignments = own_assignments()
    if request.method=="POST":
        if field("action")=="ack":
            assignment=locked(AssetAssignment,number("assignment"))
            if not assignment.active or assignment not in assignments or assignment.employee_id!=profile(current_user.id).employee_id:
                abort(403)
            return finish(Receipt(assignment_id=assignment.id,user_id=current_user.id),"Custody acknowledged","portal")
        if current_user.role.name!="Super Admin":
            abort(403)
        from app.limits import count_attempt
        count_attempt(current_user.username)
        if not current_user.check_password(request.form.get("password","")):
            abort(403)
        user=locked(User,number("user"))
        p=profile(user.id,True) or Profile(user_id=user.id)
        if request.form.get("employee"):
            p.employee_id=Employee.query.filter_by(id=number("employee"),is_deleted=False).first_or_404().id
        else:
            p.employee_id=None
        p.provider=field("provider",20,False) or None
        p.subject=field("subject",255,False) or None
        if p.provider not in {None,"entra","google"} or bool(p.provider)!=bool(p.subject):
            abort(400)
        user.revoke_sessions()
        return finish(p,"Account links updated","portal")
    admin=current_user.role.name=="Super Admin"
    return render_template("ops/portal.html",assignments=assignments,
        receipts={r.assignment_id:r.created for r in Receipt.query.filter_by(user_id=current_user.id)},
        users=User.query.all() if admin else [],employees=Employee.query.filter_by(is_deleted=False).all() if admin else [],
        profiles=Profile.query.all() if admin else [])


@bp.route("/tickets",methods=["GET","POST"])
def tickets():
    tech=operator()
    assets=Asset.query.filter_by(is_deleted=False).all() if tech else [a.asset for a in own_assignments() if a.asset]
    staff=[u for u in User.query.filter_by(active=True) if u.has_permission("assets.manage")] if tech else []
    hours={"Critical":4,"High":12,"Normal":48,"Low":96}
    if request.method=="POST":
        action=field("action")
        if action=="open":
            priority=field("priority")
            key=number("asset") if request.form.get("asset") else None
            if priority not in hours or (key and key not in {a.id for a in assets}):
                abort(400)
            ticket=Ticket(owner_id=current_user.id,asset_id=key,title=field("title"),details=field("details",3000),
                          priority=priority,due=datetime.utcnow()+timedelta(hours=hours[priority]))
            notify_permission("assets.manage","New support request",ticket.title,"info","/ops/tickets")
            return finish(ticket,"Ticket opened","tickets")
        require_operator()
        ticket=locked(Ticket,number("ticket"))
        if ticket.resolved:
            abort(409)
        if action=="assign":
            who=number("technician")
            if who not in {u.id for u in staff}:
                abort(400)
            ticket.technician_id=who
            notify_user(db.session.get(User,who),"Ticket assigned",ticket.title,link="/ops/tickets")
        elif action=="resolve":
            if ticket.technician_id!=current_user.id and current_user.role.name!="Super Admin":
                abort(403)
            ticket.resolution=field("resolution",2000)
            ticket.resolved=datetime.utcnow()
        else:
            abort(400)
        notify_user(ticket.owner,"Ticket updated",ticket.title,link="/ops/tickets")
        return finish(ticket,"Ticket updated","tickets")
    q=Ticket.query if tech else Ticket.query.filter_by(owner_id=current_user.id)
    return render_template("ops/tickets.html",rows=q.order_by(Ticket.resolved.asc().nullsfirst(),Ticket.due).all(),
                           staff=staff,assets=assets,hours=hours,now=datetime.utcnow())


@bp.route("/orders",methods=["GET","POST"])
def orders():
    require_operator()
    if request.method=="POST":
        action=field("action")
        if action=="vendor":
            return finish(Vendor(name=field("name"),contact=field("contact")),"Vendor registered","orders")
        if action=="submit":
            kind=field("kind")
            row=Proposal(requester_id=current_user.id,kind=kind,reason=field("reason",1000))
            if kind=="Purchase":
                row.vendor=Vendor.query.get_or_404(number("vendor"))
                row.price=money("price",Decimal("0.01"))
                row.quantity=number("quantity",10000)
                row.expected=day("expected")
                row.quote=field("quote",120)
            elif kind in {"Allocation","Transfer","Disposal"}:
                row.asset=Asset.query.filter_by(id=number("asset"),is_deleted=False).first_or_404()
                row.original_holder=row.asset.current_employee_id
                if kind!="Disposal":
                    row.employee=Employee.query.filter_by(id=number("employee"),is_deleted=False).first_or_404()
            else:
                abort(400)
            notify_permission("assets.manage","Approval requested",kind,"info","/ops/orders")
            return finish(row,"Request submitted","orders")
        row=locked(Proposal,number("proposal"))
        if action=="receive":
            if row.status!="Approved" or row.kind!="Purchase":
                abort(409)
            row.invoice=field("invoice",120)
            row.received=date.today()
            row.status="Received"
            return finish(row,"Purchase received","orders")
        if row.requester_id==current_user.id:
            abort(403)
        if row.status!="Pending" or action not in {"approve","reject"}:
            abort(409)
        row.approver_id=current_user.id
        row.decision=field("decision",500)
        if action=="approve" and row.asset:
            a=row.asset
            lock_asset(a)
            if row.original_holder!=a.current_employee_id:
                abort(409,"Custody changed. Submit a new request.")
            if row.kind=="Allocation":
                assign_asset(a,row.employee,remarks=row.reason,actor=current_user)
            elif row.kind=="Transfer":
                if not a.active_assignment or a.current_employee_id==row.employee_id:
                    abort(409)
                transfer_asset(a,new_employee=row.employee,reason=row.reason,requested_by=row.requester,
                               approved_by=current_user,actor=current_user)
            elif row.kind=="Disposal":
                if a.active_assignment or a.current_status not in {"Available","Retired","Damaged"}:
                    abort(409)
                a.current_status="Disposed"
                a.ip_address=None
                add_history(a,"Disposal","Disposal approved",row.reason,unit=a.current_unit,actor=current_user)
        row.status="Approved" if action=="approve" else "Rejected"
        notify_user(row.requester,"Decision recorded",row.kind+" · "+row.status,link="/ops/orders")
        return finish(row,"Decision recorded","orders")
    return render_template("ops/orders.html",vendors=Vendor.query.all(),rows=Proposal.query.order_by(Proposal.id.desc()).all(),
        assets=Asset.query.filter_by(is_deleted=False).all(),employees=Employee.query.filter_by(is_deleted=False).all())
