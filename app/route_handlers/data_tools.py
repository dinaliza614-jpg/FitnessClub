"""Admin screens for CSV import, bulk operations and database backups."""
import csv
import io
import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from flask import Response, abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user
from app import db
from app.models import Booking
from app.modules.data_tools import preview_clients_csv, import_clients, bulk_update_bookings, create_backup, list_backups, restore_backup
from app.routes import bp, _audit


def _require_manager():
    if current_user.role not in {"main_admin", "admin"}:
        abort(403)


def _staging_file(token):
    if not token or not re.fullmatch(r"[a-f0-9]{32}", token):
        return None
    return Path(current_app.instance_path) / "import_staging" / (token + ".json")


@bp.route("/data-tools", methods=["GET", "POST"])
def data_tools():
    _require_manager()
    token = session.get("client_import_token")
    staged = _staging_file(token)
    preview = None
    if staged and staged.is_file():
        try:
            preview = json.loads(staged.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            staged.unlink(missing_ok=True)
            session.pop("client_import_token", None)
    if request.method == "POST":
        upload = request.files.get("file")
        if not upload or not upload.filename.lower().endswith(".csv"):
            flash("Выберите таблицу, сохранённую из Excel в текстовом формате с разделителями.", "error")
        else:
            try:
                preview = preview_clients_csv(upload.read())
                staging_dir = Path(current_app.instance_path) / "import_staging"
                staging_dir.mkdir(parents=True, exist_ok=True)
                token = uuid.uuid4().hex
                (staging_dir / (token + ".json")).write_text(json.dumps(preview, ensure_ascii=False), encoding="utf-8")
                session["client_import_token"] = token
                flash("Проверка завершена: " + str(sum(bool(row["valid"]) for row in preview)) + " строк можно импортировать.", "success")
            except ValueError as error:
                preview = None
                flash(str(error), "error")
    backup_rows = [
        {
            "name": path.name,
            "created_at": datetime.fromtimestamp(path.stat().st_mtime).strftime("%d.%m.%Y %H:%M"),
            "size_kb": round(path.stat().st_size / 1024, 1),
        }
        for path in list_backups()
    ]
    return render_template("data_tools.html", preview=preview, backups=backup_rows,
        bookings=Booking.query.order_by(Booking.id.desc()).limit(250).all(),
        bulk_results=session.pop("bulk_results", []),
        has_import_errors=bool(session.get("client_import_errors")))


@bp.post("/data-tools/import/confirm")
def confirm_client_import():
    _require_manager()
    token = session.pop("client_import_token", None)
    staged = _staging_file(token)
    if not staged or not staged.is_file():
        flash("Сначала загрузите таблицу и нажмите «Проверить файл».", "error")
        return redirect(url_for("web.data_tools"))
    try:
        rows = json.loads(staged.read_text(encoding="utf-8"))
        created, rejected = import_clients(rows, actor=current_user.username)
        flash("Импорт завершён: добавлено " + str(created) + ", отклонено " + str(len(rejected)) + ".",
              "success" if not rejected else "error")
        if rejected:
            session["client_import_errors"] = rejected
    except Exception:
        db.session.rollback()
        flash("Импорт отменён: ошибка сохранения. Транзакция отменена.", "error")
    finally:
        staged.unlink(missing_ok=True)
    return redirect(url_for("web.data_tools"))


@bp.post("/data-tools/bulk")
def bulk_bookings():
    _require_manager()
    try:
        results = bulk_update_bookings(request.form.getlist("booking_ids"),
            request.form.get("operation", ""), current_user.id, current_user.username)
        succeeded = sum(bool(item[1]) for item in results)
        failed = len(results) - succeeded
        flash("Массовая операция: успешно " + str(succeeded) + ", ошибок " + str(failed) + ".",
              "success" if not failed else "error")
        session["bulk_results"] = results
    except (ValueError, TypeError) as error:
        db.session.rollback()
        message = str(error) if isinstance(error, ValueError) else "Не удалось выполнить операцию. Обновите страницу и попробуйте ещё раз."
        flash(message, "error")
    return redirect(url_for("web.data_tools"))


@bp.post("/data-tools/backup")
def backup_database():
    _require_manager()
    try:
        path = create_backup()
        _audit("backup_create", "database", new_values={"filename": path.name})
        flash("Резервная копия успешно создана.", "success")
    except Exception as error:
        db.session.rollback()
        flash("Не удалось создать резервную копию. Проверьте свободное место и попробуйте ещё раз.", "error")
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
        _audit("backup_restore", "database", new_values={"filename": filename})
        flash("Данные восстановлены из резервной копии. Перед этим текущая версия была сохранена отдельно.", "success")
    except Exception as error:
        db.session.rollback()
        flash("Не удалось восстановить данные из выбранной копии. Проверьте файл и попробуйте ещё раз.", "error")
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
        headers={"Content-Disposition": 'attachment; filename="otchet_ob_oshibkah.csv"'})
