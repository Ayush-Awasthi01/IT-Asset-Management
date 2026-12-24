import calendar
import json
import os
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from threading import BoundedSemaphore
import click
import requests
from flask import request, render_template, abort

from app.models import Asset, AssetAssignment, MaintenanceRecord
from app.services.notifications import notify_permission
from app.utils.decorators import permission_required
from app.limits import count_attempt
from flask_login import current_user
from . import bp, db, field, operator
from .models import License, Coverage, Reminder, Ticket

topics = {"warranty":"Warranties expiring in 30 days", "returns":"Overdue returns",
          "repair":"Devices under repair", "available":"Available equipment",
          "replacement":"Replacement candidates", "assigned":"Assigned equipment"}
gate = BoundedSemaphore(1)


def metrics():
    today=date.today()
    results=[]
    departments=defaultdict(lambda: [0,Decimal(0),Decimal(0)])
    for a in Asset.query.filter_by(is_deleted=False).order_by(Asset.asset_id):
        if a.current_status=="Disposed":
            continue
        months=None
        if a.purchase_date:
            months=max(0,(today.year-a.purchase_date.year)*12+today.month-a.purchase_date.month
                       -int(today.day<a.purchase_date.day))
        price=a.purchase_price
        book=None if months is None or price is None else round(price*max(0,60-months)/60,2)
        repairs=sum((r.repair_cost or Decimal(0)) for r in a.maintenance_records)
        recent=sum(r.reported_date>=today-timedelta(days=365) for r in a.maintenance_records)
        # Annualized incident rate over observed history, capped at two years.
        window=min(730,(today-a.purchase_date).days) if a.purchase_date else 0
        incidents=sum(today-timedelta(days=window)<=r.reported_date<=today for r in a.maintenance_records)
        forecast=round(incidents*90/window,2) if window>=90 else None
        reasons=[]
        if months is not None and months>=60:
            reasons.append("5+ years old")
        if recent>=2:
            reasons.append("Repeated repairs")
        if price and repairs>=price*Decimal("0.5"):
            reasons.append("High repair spend")
        dept=a.current_employee.department if a.current_employee else None
        group=departments[dept.name if dept else "Unallocated"]
        group[0]+=1
        group[1]+=price or 0
        group[2]+=repairs
        results.append(dict(asset=a,months=months,book=book,repairs=repairs,recent=recent,reasons=reasons,forecast=forecast))
    return results,departments


@bp.get("/insights")
@permission_required("reports.view")
def insights():
    rows,departments=metrics()
    timeline=sorted((r for r in rows if r["forecast"] is not None),key=lambda r:r["forecast"],reverse=True)
    return render_template("ops/insights.html",rows=rows,departments=departments,
        projection=round(sum(r["forecast"] for r in timeline),2),eligible=len(timeline),
        book=sum(r["book"] or 0 for r in rows),budget=sum(r["asset"].purchase_price or 0 for r in rows if r["reasons"]),
        usage=round(100*sum(bool(r["asset"].current_employee_id) for r in rows)/max(1,len(rows))))


def classify(question):
    if os.getenv("LOCAL_ASSISTANT")=="1" and gate.acquire(blocking=False):
        try:
            with requests.Session() as http:
                http.trust_env=False
                r=http.post("http://127.0.0.1:11434/api/generate",json={
                    "model":"llama3:latest","stream":False,"options":{"temperature":0,"num_predict":32},
                    "system":"Classify the inventory question. Only return a topic from the schema, or unknown.",
                    "prompt":question,"format":{"type":"object","properties":{"topic":{"type":"string","enum":[*topics,"unknown"]}},"required":["topic"]}},
                    timeout=(1,25),allow_redirects=False)
                answer=json.loads(r.json()["response"])["topic"]
                if answer in topics:
                    return answer,"Local model"
        except (requests.RequestException,ValueError,KeyError,TypeError):
            pass
        finally:
            gate.release()
    for topic,words in {"warranty":["warrant","expir"],"returns":["overdue","return"],"replacement":["replac","oldest"],
                        "repair":["repair","maintenance"],"available":["available","unassigned","spare"],"assigned":["assigned","issued"]}.items():
        if any(w in question.lower() for w in words):
            return topic,"Keyword search"
    return None,"No matching topic"


@bp.route("/assistant",methods=["GET","POST"])
@permission_required("assets.view")
def assistant():
    question=""
    answer=None
    result=[]
    engine=""
    if request.method=="POST":
        count_attempt("assistant-"+str(current_user.id))
        question=field("question",240)
        topic,engine=classify(question)
        answer=topics.get(topic,"Try a question about warranties, overdue returns, replacements, repairs or availability.")
        today=date.today()
        start,end=today,today+timedelta(days=30)
        if topic=="warranty" and "next month" in question.lower():
            start=(today.replace(day=28)+timedelta(days=4)).replace(day=1)
            end=start.replace(day=calendar.monthrange(start.year,start.month)[1])
            answer="Warranties expiring in "+start.strftime("%B %Y")
        for row in (metrics()[0] if topic else []):
            a=row["asset"]
            if "laptop" in question.lower() and a.category.name.lower()!="laptop":
                continue
            active=a.active_assignment
            if (topic=="warranty" and a.warranty_end_date and start<=a.warranty_end_date<=end or
                topic=="returns" and active and active.expected_return_date and active.expected_return_date<today or
                topic=="replacement" and row["reasons"] or
                a.current_status=={"available":"Available","assigned":"Assigned","repair":"Under Repair"}.get(topic)):
                result.append((a,a.warranty_end_date if topic=="warranty" else active.expected_return_date if topic=="returns" else ", ".join(row["reasons"]) if topic=="replacement" else a.current_status))
    return render_template("ops/assistant.html",question=question,engine=engine,answer=answer,result=result)


def reminders():
    today=date.today()
    count=0
    def alert(key,message,link):
        nonlocal count
        if not Reminder.query.filter_by(reference=key).first():
            db.session.add(Reminder(reference=key))
            notify_permission("assets.manage","Operations alert",message,"warning",link)
            count+=1
    for model,col,label,path in [(Asset,Asset.warranty_end_date,"Warranty","/assets/"),
            (License,License.expires,"License","/ops/licenses"),(Coverage,Coverage.expiry,"Insurance","/ops/insights")]:
        for row in model.query.filter(col.between(today,today+timedelta(days=30))):
            if model==Asset and (row.is_deleted or row.current_status=="Disposed"):
                continue
            due=getattr(row,col.key)
            name=row.asset_id if model==Asset else row.product if model==License else row.asset.asset_id
            alert(f"{label}:{row.id}:{due}",f"{label} for {name} expires {due}",path)
    for row in AssetAssignment.query.filter(AssetAssignment.active.is_(True),AssetAssignment.expected_return_date<today):
        alert(f"return:{row.id}",f"{row.asset.asset_id} is overdue","/assignments")
    for row in Ticket.query.filter(Ticket.resolved.is_(None),Ticket.due<datetime.utcnow()):
        alert(f"sla:{row.id}",f"Ticket #{row.id} exceeded SLA","/ops/tickets")
    for row in MaintenanceRecord.query.filter(MaintenanceRecord.status=="Open",MaintenanceRecord.reported_date<today-timedelta(days=7)):
        alert(f"repair:{row.id}",f"{row.asset.asset_id} has been in repair over a week","/maintenance")
    for a in Asset.query.filter(Asset.is_deleted.is_(False),Asset.ip_address.isnot(None)):
        if a.ip_address and Asset.query.filter_by(current_unit_id=a.current_unit_id,ip_address=a.ip_address,is_deleted=False).count()>1:
            alert(f"ip:{a.current_unit_id}:{a.ip_address}",f"Repeated IP in unit {a.current_unit_id}: {a.ip_address}","/network/?mode=duplicates")
    db.session.commit()
    return count


def configure(app):
    @app.cli.command("alerts")
    def alerts():
        click.echo(f"New alerts: {reminders()}")
