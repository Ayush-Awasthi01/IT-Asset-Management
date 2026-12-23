from flask import abort, Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.forms import ImportForm
from app.services.imports import import_workbook, template_workbook
from app.utils.decorators import permission_required

bp = Blueprint("imports", __name__, url_prefix="/imports")


@bp.route("/", methods=["GET", "POST"])
@permission_required("imports.manage")
def index():
    form = ImportForm()
    result = None
    if form.validate_on_submit():
        result = import_workbook(form.kind.data, form.file.data, actor=current_user)
        if result["failed"]:
            flash("Import was rolled back because validation errors were found.", "danger")
        else:
            flash("Import completed.", "success")
    return render_template("imports/index.html", form=form, result=result)


@bp.route("/template/<kind>")
@permission_required("imports.manage")
def template(kind):
    from app.services.imports import TEMPLATES
    if kind not in TEMPLATES:
        abort(404)
    return send_file(
        template_workbook(kind),
        as_attachment=True,
        download_name=f"{kind}-template.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
