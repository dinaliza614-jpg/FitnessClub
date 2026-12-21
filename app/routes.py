import csv
import io
from datetime import date, time, timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user, login_required
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app import db
from app.modules import clients as client_service
from app.modules import trainers as trainer_service
from app.modules.audit import record_action
from app.models import ActionLog, Attendance, Booking, Client, Employee, Subscription, Trainer, Training

bp = Blueprint("web", __name__)

ROLE_LABELS = {
    "main_admin": "Главный администратор",
    "admin": "Администратор",
    "trainer": "Тренер",
    "visitor": "Посетитель",
}


@bp.before_app_request
def enforce_roles():
    if request.endpoint in {"web.login", "web.register", "static"}:
        return None
    if request.endpoint is None:
        return None
    if not current_user.is_authenticated:
        return redirect(url_for("web.login", next=request.path))
    path = request.path
    role = current_user.role
    if role == "main_admin":
        return None
    if role == "admin":
        if path.startswith("/staff"):
            abort(403)
        return None
    if role == "trainer":
        allowed = path.startswith("/trainings") or path.startswith("/attendance") or path.startswith("/analytics") or path.startswith("/logout")
        if not allowed:
            abort(403)
        if request.method == "POST" and path.startswith("/trainings"):
            abort(403)
        return None
    if role == "visitor":
        allowed = path.startswith("/trainings") or path.startswith("/logout")
        if not allowed or request.method != "GET":
            abort(403)
        return None
    abort(403)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        destination = "web.trainings" if current_user.role in {"trainer", "visitor"} else "web.dashboard"
        return redirect(url_for(destination))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        employee = Employee.query.filter_by(username=username, is_active=True).first()
        if employee and check_password_hash(employee.password_hash, password):
            login_user(employee)
            _audit("login", "employee", employee.id, new_values={"username": employee.username})
            destination = "web.trainings" if employee.role in {"trainer", "visitor"} else "web.dashboard"
            return redirect(url_for(destination))
        flash("Неверный логин или пароль.", "error")
    return render_template("login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("web.trainings" if current_user.role in {"trainer", "visitor"} else "web.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(username) < 3 or len(username) > 80:
            flash("Логин должен содержать от 3 до 80 символов.", "error")
        elif len(password) < 8:
            flash("Пароль должен содержать не менее 8 символов.", "error")
        elif password != confirm:
            flash("Пароли не совпадают.", "error")
        elif Employee.query.filter_by(username=username).first():
            flash("Пользователь с таким логином уже существует.", "error")
        else:
            employee = Employee(
                username=username,
                password_hash=generate_password_hash(password),
                role="visitor",
            )
            db.session.add(employee)
            db.session.commit()
            _audit("register", "employee", employee.id, new_values={"username": username, "role": "visitor"})
            login_user(employee)
            flash("Регистрация завершена. Добро пожаловать!", "success")
            return redirect(url_for("web.trainings"))
    return render_template("register.html")


@bp.get("/logout")
@login_required
def logout():
    employee_id = current_user.id
    logout_user()
    flash("Вы вышли из системы.", "success")
    return redirect(url_for("web.login"))


@bp.route("/staff", methods=["GET", "POST"])
@login_required
def staff():
    if current_user.role != "main_admin":
        abort(403)
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        if len(username) < 3 or len(password) < 8 or role not in {"admin", "trainer", "visitor"}:
            flash("Логин — от 3 символов, пароль — от 8. Выберите допустимую роль.", "error")
        elif Employee.query.filter_by(username=username).first():
            flash("Пользователь с таким логином уже существует.", "error")
        else:
            employee = Employee(username=username, password_hash=generate_password_hash(password), role=role)
            db.session.add(employee)
            db.session.commit()
            _audit("create", "employee", employee.id, new_values={"username": username, "role": role})
            flash("Учётная запись создана.", "success")
            return redirect(url_for("web.staff"))
    return render_template("staff.html", employees=Employee.query.order_by(Employee.id).all(), role_labels=ROLE_LABELS)


@bp.post("/staff/<int:employee_id>/role")
@login_required
def update_staff_role(employee_id):
    if current_user.role != "main_admin":
        abort(403)
    employee = db.get_or_404(Employee, employee_id)
    role = request.form.get("role", "")
    if employee.id == current_user.id:
        flash("Нельзя менять собственную роль.", "error")
    elif role not in {"main_admin", "admin", "trainer", "visitor"}:
        flash("Неизвестная роль.", "error")
    else:
        old_role = employee.role
        employee.role = role
        db.session.commit()
        _audit("role_change", "employee", employee.id, old_values={"role": old_role}, new_values={"role": role})
        flash("Роль пользователя обновлена.", "success")
    return redirect(url_for("web.staff"))



def _audit(action, entity_type, entity_id=None, result="success", old_values=None, new_values=None):
    record_action(action, entity_type, entity_id, result, old_values, new_values)
    db.session.commit()


def _csv_response(filename, headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(headers)
    writer.writerows(rows)
    data = io.BytesIO(stream.getvalue().encode("utf-8-sig"))
    return Response(
        data.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



# Route handlers register themselves on the shared "web" blueprint.
from app.route_handlers import clients, trainers, operations, reports  # noqa: E402,F401
