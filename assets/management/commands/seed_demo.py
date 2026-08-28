from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from assets.models import Department, Location, Vendor

class Command(BaseCommand):
    help="Create initial admin/support data."
    def handle(self,*args,**kwargs):
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin","admin@example.com","ChangeMe@123")
        defaults=[("Information Technology","IT"),("Editorial","EDT"),("Marketing","MKT"),("Finance","FIN"),("HR","HR")]
        for name,code in defaults: Department.objects.get_or_create(name=name,defaults={"code":code})
        for name in ["Delhi","Noida","Lucknow","Kanpur"]: Location.objects.get_or_create(name=name)
        for name in ["Dell","HP","Lenovo","Cisco","Samsung","Fortinet"]: Vendor.objects.get_or_create(name=name)
        self.stdout.write(self.style.SUCCESS("Demo admin and reference data ready. Change the demo password immediately."))
