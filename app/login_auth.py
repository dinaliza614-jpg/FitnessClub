from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user
from sqlalchemy import func, or_
from werkzeug.security import check_password_hash

from app import db
from app.models import Client, Employee
from app.modules.audit import record_action


def login():
    """Authenticate an active account by username or linked client's email."""
    if current_user.is_authenticated:
        destination = "web.trainings" if current_user.role in {"trainer", "visitor"} else "web.dashboard"
        return redirect(url_for(destination))

    if request.method == "POST":
        identifier = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        employee = (
            Employee.query.outerjoin(Client, Employee.client_id == Client.id)
            .filter(
                Employee.is_active.is_(True),
                or_(
                    Employee.username == identifier,
                    func.lower(Employee.email) == identifier.lower(),
                    func.lower(Client.email) == identifier.lower(),
                ),
            )
            .first()
        )

        if employee and check_password_hash(employee.password_hash, password):
            if employee.role == "visitor" and employee.client_id and employee.client and employee.client.archive_record:
                flash("Клиентская карточка находится в архиве. Обратитесь к администратору клуба.", "error")
            else:
                login_user(employee)
                record_action(
                    "login", "employee", employee.id, "success", None,
                    {"username": employee.username},
                    actor=employee.username,
                )
                db.session.commit()
                destination = "web.trainings" if employee.role in {"trainer", "visitor"} else "web.dashboard"
                return redirect(url_for(destination))
        else:
            flash("Неверный логин или пароль.", "error")

    return render_template("login.html")
