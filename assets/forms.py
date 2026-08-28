from django import forms
from .models import Asset, Employee, MaintenanceRecord, Ticket, Department, Location, Vendor

class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            cls = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{cls} form-control".strip()

class AssetForm(StyledModelForm):
    class Meta:
        model = Asset
        fields = ["asset_id","asset_type","asset_name","serial_number","assigned_to","department","location","acquisition_date","warranty_expiry_date","status","risk_level","maintenance_cost","license_expiry_date","vendor","compliance_status","notes"]
        widgets = {"acquisition_date": forms.DateInput(attrs={"type":"date"}), "warranty_expiry_date": forms.DateInput(attrs={"type":"date"}), "license_expiry_date": forms.DateInput(attrs={"type":"date"}), "notes": forms.Textarea(attrs={"rows":4})}

class EmployeeForm(StyledModelForm):
    class Meta:
        model = Employee
        fields = ["employee_code","full_name","email","department","location","designation","phone","is_active"]

class MaintenanceForm(StyledModelForm):
    class Meta:
        model = MaintenanceRecord
        fields = ["asset","issue","priority","status","vendor","scheduled_date","completed_date","cost","notes"]
        widgets = {"scheduled_date": forms.DateInput(attrs={"type":"date"}), "completed_date": forms.DateInput(attrs={"type":"date"}), "notes": forms.Textarea(attrs={"rows":4})}

class TicketForm(StyledModelForm):
    class Meta:
        model = Ticket
        fields = ["ticket_no","title","description","asset","requester","status","priority","assigned_to"]
        widgets = {"description": forms.Textarea(attrs={"rows":5})}

class DepartmentForm(StyledModelForm):
    class Meta: model = Department; fields = ["name","code","manager_name","is_active"]
class LocationForm(StyledModelForm):
    class Meta: model = Location; fields = ["name","city","unit"]
class VendorForm(StyledModelForm):
    class Meta: model = Vendor; fields = ["name","contact_person","email","phone"]


from .models import AssignmentHistory

class AssignmentForm(forms.Form):
    employee = forms.ModelChoiceField(queryset=Employee.objects.filter(is_active=True))
    remarks = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows":3}))

class ReturnAssetForm(forms.Form):
    remarks = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows":3}))
