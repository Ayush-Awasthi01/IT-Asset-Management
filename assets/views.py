from datetime import date
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .forms import AssetForm, EmployeeForm, MaintenanceForm, TicketForm, AssignmentForm, ReturnAssetForm
from .models import Asset, Employee, MaintenanceRecord, Ticket, Department, Location, Vendor, AssignmentHistory, AuditLog

def audit(request, action, obj, details=None):
    AuditLog.objects.create(actor=request.user if request.user.is_authenticated else None, action=action, model_name=obj.__class__.__name__, object_id=str(obj.pk), details=details or {}, ip_address=request.META.get("REMOTE_ADDR"))

@login_required
def dashboard(request):
    assets = Asset.objects.select_related("assigned_to","department","location","vendor")
    today = timezone.localdate()
    context = {
        "total_assets": assets.count(),
        "assigned_assets": assets.filter(status="Assigned").count(),
        "available_assets": assets.filter(status__in=["Available","In Stock"]).count(),
        "maintenance_due": MaintenanceRecord.objects.filter(status__in=["Open","In Progress"]).count(),
        "open_tickets": Ticket.objects.filter(status__in=["Open","In Progress"]).count(),
        "assets_by_status": list(assets.values("status").annotate(total=Count("id")).order_by("status")),
        "assets_by_type": list(assets.values("asset_type").annotate(total=Count("id")).order_by("-total")[:8]),
        "assets_by_department": list(assets.values("department__name").annotate(total=Count("id")).order_by("-total")[:8]),
        "recent_assets": assets.order_by("-created_at")[:8],
        "maintenance_alerts": MaintenanceRecord.objects.select_related("asset").filter(status__in=["Open","In Progress"]).order_by("scheduled_date")[:6],
        "warranty_alerts": assets.filter(warranty_expiry_date__isnull=False, warranty_expiry_date__lte=today).order_by("warranty_expiry_date")[:6],
    }
    return render(request, "assets/dashboard.html", context)

@login_required
def asset_list(request):
    qs = Asset.objects.select_related("assigned_to","department","location","vendor").all()
    q = request.GET.get("q", "").strip(); status = request.GET.get("status", ""); risk = request.GET.get("risk", "")
    if q: qs = qs.filter(Q(asset_id__icontains=q)|Q(asset_type__icontains=q)|Q(asset_name__icontains=q)|Q(serial_number__icontains=q)|Q(assigned_to__full_name__icontains=q)|Q(vendor__name__icontains=q))
    if status: qs = qs.filter(status=status)
    if risk: qs = qs.filter(risk_level=risk)
    return render(request, "assets/asset_list.html", {"assets": qs.order_by("-created_at"), "q": q, "status": status, "risk": risk})

@login_required
def asset_create(request):
    form = AssetForm(request.POST or None)
    if form.is_valid():
        obj = form.save(); audit(request, "Created asset", obj); messages.success(request, "Asset created successfully."); return redirect(obj)
    return render(request, "assets/form.html", {"form": form, "title": "Add Asset", "submit": "Create Asset"})

@login_required
def assign_asset(request, pk):
    asset = get_object_or_404(Asset, pk=pk)
    if request.method != "POST":
        return redirect(asset)
    form = AssignmentForm(request.POST)
    if form.is_valid():
        employee = form.cleaned_data["employee"]
        now = timezone.now()
        AssignmentHistory.objects.create(asset=asset, employee=employee, action="Assigned", assigned_at=now, remarks=form.cleaned_data["remarks"], performed_by=request.user)
        asset.assigned_to = employee
        asset.department = employee.department
        asset.location = employee.location
        asset.status = "Assigned"
        asset.save(update_fields=["assigned_to","department","location","status","updated_at"])
        audit(request, "Assigned asset", asset, {"employee": employee.employee_code})
        messages.success(request, f"{asset.asset_id} assigned to {employee.full_name}.")
    return redirect(asset)

@login_required
def return_asset(request, pk):
    asset = get_object_or_404(Asset, pk=pk)
    if request.method != "POST":
        return redirect(asset)
    form = ReturnAssetForm(request.POST)
    if form.is_valid() and asset.assigned_to:
        now = timezone.now()
        AssignmentHistory.objects.create(asset=asset, employee=asset.assigned_to, action="Returned", assigned_at=now, returned_at=now, remarks=form.cleaned_data["remarks"], performed_by=request.user)
        asset.assigned_to = None
        asset.status = "Available"
        asset.save(update_fields=["assigned_to","status","updated_at"])
        audit(request, "Returned asset", asset)
        messages.success(request, f"{asset.asset_id} returned to inventory.")
    return redirect(asset)

@login_required
def asset_detail(request, pk):
    asset = get_object_or_404(Asset.objects.select_related("assigned_to","department","location","vendor"), pk=pk)
    return render(request, "assets/asset_detail.html", {"asset": asset, "employees": Employee.objects.filter(is_active=True).order_by("full_name"), "history": asset.assignment_history.select_related("employee","performed_by").order_by("-assigned_at"), "maintenance": asset.maintenance_records.select_related("vendor").order_by("-created_at")[:10], "tickets": asset.tickets.select_related("requester","assigned_to").order_by("-created_at")[:10]})

@login_required
def asset_edit(request, pk):
    asset = get_object_or_404(Asset, pk=pk); form = AssetForm(request.POST or None, instance=asset)
    if form.is_valid():
        obj = form.save(); audit(request, "Updated asset", obj); messages.success(request, "Asset updated."); return redirect(obj)
    return render(request, "assets/form.html", {"form": form, "title": f"Edit {asset.asset_id}", "submit": "Save Changes"})

@login_required
def employee_list(request):
    q=request.GET.get("q","")
    qs=Employee.objects.select_related("department","location")
    if q: qs=qs.filter(Q(full_name__icontains=q)|Q(employee_code__icontains=q)|Q(email__icontains=q)|Q(department__name__icontains=q))
    return render(request,"assets/employee_list.html",{"employees":qs.order_by("full_name"),"q":q})

@login_required
def employee_create(request):
    form=EmployeeForm(request.POST or None)
    if form.is_valid():
        obj=form.save(); audit(request,"Created employee",obj); messages.success(request,"Employee created."); return redirect("employee_list")
    return render(request,"assets/form.html",{"form":form,"title":"Add Employee","submit":"Create Employee"})

@login_required
def maintenance_list(request):
    qs=MaintenanceRecord.objects.select_related("asset","vendor").order_by("-created_at")
    return render(request,"assets/maintenance_list.html",{"records":qs})

@login_required
def maintenance_create(request):
    form=MaintenanceForm(request.POST or None)
    if form.is_valid():
        obj=form.save(); audit(request,"Created maintenance record",obj); messages.success(request,"Maintenance record added."); return redirect("maintenance_list")
    return render(request,"assets/form.html",{"form":form,"title":"Schedule Maintenance","submit":"Save Maintenance"})

@login_required
def ticket_list(request):
    qs=Ticket.objects.select_related("asset","requester","assigned_to").order_by("-created_at")
    return render(request,"assets/ticket_list.html",{"tickets":qs})

@login_required
def ticket_create(request):
    form=TicketForm(request.POST or None)
    if form.is_valid():
        obj=form.save(); audit(request,"Created ticket",obj); messages.success(request,"Ticket created."); return redirect("ticket_list")
    return render(request,"assets/form.html",{"form":form,"title":"Create Support Ticket","submit":"Create Ticket"})

@login_required
def report(request):
    total_cost = Asset.objects.aggregate(total=Sum("maintenance_cost"))["total"] or 0
    return render(request,"assets/report.html",{"total_cost":total_cost,"assets":Asset.objects.count(),"employees":Employee.objects.count(),"vendors":Vendor.objects.count(),"departments":Department.objects.count(),"audit_count":AuditLog.objects.count()})

@login_required
def audit_log(request):
    return render(request,"assets/audit_log.html",{"logs":AuditLog.objects.select_related("actor").order_by("-created_at")[:250]})

@login_required
def lookup_data(request):
    return JsonResponse({"asset_status": list(Asset.objects.values("status").annotate(total=Count("id"))), "risk": list(Asset.objects.values("risk_level").annotate(total=Count("id")))})
