"""Admin screens for CSV import, bulk operations and database backups."""
import csv
import io
from flask import Response, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user
from app import db
from app.models import Booking
from app.modules.data_tools import preview_clients_csv, import_clients, bulk_update_bookings, create_backup, list_backups, restore_backup
from app.routes import bp, _audit


def _require_manager():
    if current_user.role not in {"main_admin", "admin"}:
        abort(403)


@bp.route("/data-tools", methods=["GET", "POST"])
def data_tools():
    _require_manager()
    preview = session.get("client_import_preview")
    if request.method == "POST":
        upload = request.files.get("file")
        if not upload or not upload.filename.lower().endswith(".csv"):
            flash("Выберите CSV-файл.", "error")
        else:
            try:
                preview = preview_clients_csv(upload.read())
                session["client_import_preview"] = preview
                flash(f"Проверка завершена: {sum(bool(row['valid']) for row in preview)} строк можно импортировать.", "success")
            except ValueError as error:
                preview = None
                session.pop("client_import_preview", None)
                flash(str(error), "error")
    return render_template("data_tools.html", preview=preview, backups=list_backups(),
                           bookings=Booking.query.order_by(Booking.id.desc()).limit(250).all())


@bp.post("/data-tools/import/confirm")
def confirm_client_import():
    _require_manager()
    rows = session.pop("client_import_preview", None)
    if not rows:
        flash("Сначала загрузите и проверьте CSV-файл.", "error")
        return redirect(url_for("web.data_tools"))
    try:
        created, rejected = import_clients(rows, actor=current_user.username)
        flash(f"Импорт завершён: добавлено {created}, отклонено {len(rejected)}.", "success" if not rejected else "error")
        if rejected:
            session["client_import_errors"] = rejected
    except Exception:
        db.session.rollback()
        flash("Импорт отменён: ошибка сохранения. Транзакция отменена.", "error")
    return redirect(url_for("web.data_tools"))


@bp.post("/data-tools/bulk")
def bulk_bookings():
    _require_manager()
    try:
        results = bulk_update_bookings(request.form.getlist("booking_ids"),
            request.form.get("operation", ""), current_user.id, current_user.username)
        succeeded = sum(bool(item[1]) for item in results)
        failed = len(results) - succeeded
        flash(f"Массовая операция: успешно {succeeded}, ошибок {failed}.", "success" if not failed else "error")
        session["bulk_results"] = results
    except (ValueError, TypeError) as error:
        db.session.rollback()
        flash(str(error), "error")
    return redirect(url_for("web.data_tools"))


@bp.post("/data-tools/backup")
def backup_database():
    _require_manager()
    try:
        path = create_backup()
        _audit("backup_create", "database", new_values={"filename": path.name})
        flash(f"Резервная копия создана: {path.name}", "success")
    except Exception as error:
        db.session.rollback()
        flash(f"Не удалось создать резервную копию: {error}", "error")
    return redirect(url_for("web.data_tools"))


@bp.post("/data-tools/restore")
def restore_database():
    _require_manager()
    try:
        candidates = {path.name: path for path in list_backups()}
        filename = request.form.get("filename", "")
        if filename not in candidates:
            raise ValueError("Резервная копия не найдена.")
        restore_backup(candidates[filename])
        flash(f"База восстановлена из {filename}. Перед восстановлением создана копия текущих данных.", "success")
    except Exception as error:
        db.session.rollback()
        flash(f"Восстановление не выполнено: {error}", "error")
    return redirect(url_for("web.data_tools"))


@bp.get("/data-tools/import/errors.csv")
def download_import_errors():
    _require_manager()
    errors = session.pop("client_import_errors", [])
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(["Строка", "Причина"])
    writer.writerows([[item.get("line"), item.get("error")] for item in errors])
    return Response("\ufeff" + stream.getvalue(), mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="import_errors.csv"'})
