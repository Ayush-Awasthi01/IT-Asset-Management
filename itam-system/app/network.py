from ipaddress import ip_address
from flask import Blueprint, request, render_template, abort, flash, redirect, url_for
from flask_login import current_user
from sqlalchemy import func, or_, tuple_, true
from app.extensions import db
from app.models import Asset, Employee, Unit, Location
from app.services.audit import log_action
from app.services.lifecycle import lock_asset, add_history
from app.utils.decorators import permission_required, permissions_any

bp = Blueprint("network", __name__, url_prefix="/network")


def normalize_ip(value):
    value = (value or "").strip()
    if not value:
        return None
    if "%" in value:
        raise ValueError
    address = ip_address(value)
    return str(getattr(address, "ipv4_mapped", None) or address)


def record_change(asset, previous):
    if previous != asset.ip_address:
        add_history(asset, "Network", "IP address updated",
                    f"{previous or 'Unassigned'} to {asset.ip_address or 'Unassigned'}",
                    unit=asset.current_unit, employee=asset.current_employee, actor=current_user)
        log_action("IP updated", "Asset", asset.asset_id, {"ip":previous}, {"ip":asset.ip_address})


@bp.get("/")
@permissions_any("assets.view", "assets.manage")
def index():
    query = Asset.query.filter_by(is_deleted=False)
    unit = func.coalesce(Asset.current_unit_id, -1)
    address = func.nullif(Asset.ip_address, "")
    grouped = query.with_entities(unit, address).filter(address.isnot(None)).group_by(unit, address).having(func.count(Asset.id)>1)
    duplicate = tuple_(unit, address).in_(grouped.statement)
    filters = {"all": true, "assigned": address.isnot(None), "missing": address.is_(None), "duplicates": duplicate}
    mode = request.args.get("mode", "all")
    if mode not in filters:
        abort(400)
    counts = {k:query.filter(v).count() for k,v in filters.items()}
    query = query.filter(filters[mode])
    term = request.args.get("q","").strip()
    if term:
        try:
            term = normalize_ip(term)
        except ValueError:
            pass
        query = query.filter(or_(*[col.icontains(term, autoescape=True) for col in
                                  (Asset.ip_address, Asset.asset_id, Asset.asset_tag, Asset.hostname, Asset.mac_address)],
                                Asset.current_employee.has(Employee.full_name.icontains(term, autoescape=True)),
                                Asset.current_unit.has(Unit.name.icontains(term, autoescape=True)),
                                Asset.current_location.has(Location.name.icontains(term, autoescape=True))))
    page = query.order_by(address.asc().nullslast(),Asset.id).paginate(per_page=20, error_out=False)
    ids = [a.id for a in page.items]
    flagged = {a.id for a in Asset.query.filter(Asset.id.in_(ids),duplicate)}
    return render_template("assets/network.html",pagination=page,counts=counts,mode=mode,term=term,flagged=flagged)


@bp.post("/<int:asset_id>")
@permission_required("assets.manage")
def update(asset_id):
    asset = Asset.query.filter_by(id=asset_id,is_deleted=False).first_or_404()
    lock_asset(asset)
    old = asset.ip_address
    if request.form.get("previous") != (old or ""):
        abort(409, "The address changed. Refresh before saving.")
    try:
        asset.ip_address = normalize_ip(request.form["ip_address"])
    except ValueError:
        flash("Enter an IPv4 or IPv6 address, or clear the field to release it.", "danger")
    else:
        record_change(asset, old)
        db.session.commit()
        flash("IP assignment saved.", "success")
    return redirect(url_for("network.index",q=asset.asset_id))
