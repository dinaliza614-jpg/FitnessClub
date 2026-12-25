import csv
import io
from datetime import date, time, timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for, session
from flask_login import current_user, login_user, logout_user, login_required
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app import db
from app.modules import clients as client_service
from app.modules import trainers as trainer_service
from app.modules.audit import record_action
from app.models import ActionLog, Attendance, Booking, Client, Employee, Notification, Subscription, Trainer, Training
from app.modules.notifications import notify_user, notify_role

bp = Blueprint("web", __name__)

ROLE_LABELS = {
    "main_admin": "Главный администратор",
    "admin": "Администратор",
    "trainer": "Тренер",
    "visitor": "Посетитель",
}


def _password_is_valid(password):
    """Require at least 8 characters, one ASCII Latin letter and one digit."""
    return (
        len(password) >= 8
        and any(("a" <= char.lower() <= "z") for char in password)
        and any("0" <= char <= "9" for char in password)
    )


def _password_validation_message():
    return "Пароль должен содержать не менее 8 символов, минимум одну латинскую букву и минимум одну цифру."


# Default-deny authorization by endpoint, not by URL prefix. Every new route
# must be explicitly assigned to a role before it becomes accessible.
ROLE_ENDPOINTS = {
    "admin": {
        "web.dashboard", "web.clients", "web.client_archive", "web.archive_client", "web.restore_client", "web.export_clients", "web.export_clients_xlsx", "web.edit_client", "web.delete_client",
        "web.trainers", "web.edit_trainer", "web.delete_trainer",
        "web.subscriptions", "web.freeze_subscription", "web.trainings", "web.export_trainings",
        "web.bookings", "web.cancel_booking", "web.attendance", "web.export_trainings_xlsx",
        "web.analytics", "web.export_analytics", "web.export_analytics_xlsx", "web.logs", "web.export_logs", "web.export_logs_xlsx", "web.data_tools", "web.confirm_client_import", "web.bulk_bookings", "web.backup_database", "web.restore_database", "web.download_import_errors", "web.logout", "web.profile", "web.settings", "web.notifications", "web.mark_notifications_read",
    },
    "trainer": {
        "web.trainings", "web.attendance", "web.trainer_clients", "web.trainer_sessions", "web.cancel_individual_session", "web.logout", "web.profile", "web.settings", "web.notifications", "web.mark_notifications_read",
    },
    "visitor": {"web.trainings", "web.my_bookings", "web.my_membership", "web.create_my_booking", "web.cancel_my_booking", "web.logout", "web.profile", "web.settings", "web.notifications", "web.mark_notifications_read"},
}


@bp.before_app_request
def enforce_roles():
    endpoint = request.endpoint
    if endpoint in {"web.login", "web.register", "static"} or endpoint is None:
        return None
    if endpoint == "web.dashboard" and not current_user.is_authenticated:
        return None
    if not current_user.is_authenticated:
        return redirect(url_for("web.login", next=request.path))
    account_is_active = db.session.query(Employee.is_active).filter_by(id=current_user.id).scalar()
    if not account_is_active:
        logout_user()
        return redirect(url_for("web.login"))
    if current_user.role == "visitor" and current_user.client_id and current_user.client and current_user.client.archive_record:
        logout_user()
        flash("Ваша клиентская карточка находится в архиве. Обратитесь к администратору клуба.", "error")
        return redirect(url_for("web.login"))
    if current_user.role == "main_admin":
        return None
    # The root URL is the staff dashboard. Trainers and visitors should land
    # on their permitted schedule page instead of receiving a confusing 403.
    if endpoint == "web.dashboard" and current_user.role in {"trainer", "visitor"}:
        return redirect(url_for("web.trainings"))
    if endpoint not in ROLE_ENDPOINTS.get(current_user.role, set()):
        abort(403)
    if current_user.role == "visitor" and request.method != "GET" and endpoint not in {"web.profile", "web.mark_notifications_read", "web.create_my_booking", "web.cancel_my_booking"}:
        abort(403)
    if current_user.role == "trainer" and endpoint == "web.trainings" and request.method != "GET":
        abort(403)
    return None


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
            if employee.role == "visitor" and employee.client_id and employee.client and employee.client.archive_record:
                flash("Клиентская карточка находится в архиве. Обратитесь к администратору клуба.", "error")
            else:
                login_user(employee)
                _audit("login", "employee", employee.id, new_values={"username": employee.username})
                destination = "web.trainings" if employee.role in {"trainer", "visitor"} else "web.dashboard"
                return redirect(url_for(destination))
        else:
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
        elif not _password_is_valid(password):
            flash(_password_validation_message(), "error")
        elif password != confirm:
            flash("Пароли не совпадают.", "error")
        elif Employee.query.filter_by(username=username).first():
            flash("Пользователь с таким логином уже существует.", "error")
        else:
            try:
                full_name, phone, email = client_service.validate_client_data(
                    request.form.get("full_name"), request.form.get("phone"), request.form.get("email")
                )
                if Client.query.filter_by(phone=phone).first():
                    raise ValueError("Клиент с таким телефоном уже зарегистрирован.")
                if email and Client.query.filter_by(email=email).first():
                    raise ValueError("Клиент с таким адресом электронной почты уже зарегистрирован.")
                client = Client(full_name=full_name, phone=phone, email=email)
                db.session.add(client)
                db.session.flush()
                employee = Employee(
                    username=username,
                    password_hash=generate_password_hash(password),
                    role="visitor",
                    client_id=client.id,
                )
                db.session.add(employee)
                db.session.commit()
                _audit("register", "employee", employee.id, new_values={
                    "username": username, "role": "visitor", "client_id": client.id
                })
                login_user(employee)
                flash("Учётная запись создана. Теперь выберите тренировку в расписании.", "success")
                return redirect(url_for("web.trainings"))
            except (ValueError, IntegrityError) as error:
                db.session.rollback()
                flash(str(error) if isinstance(error, ValueError) else "Такая учётная запись или контактные данные уже существуют.", "error")
    return render_template("register.html")

@bp.get("/logout")
@login_required
def logout():
    employee_id = current_user.id
    _audit("logout", "employee", employee_id, new_values={"username": current_user.username})
    logout_user()
    flash("Вы вышли из системы.", "success")
    return redirect(url_for("web.login"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    client_profile = current_user.client if current_user.role == "visitor" and current_user.client_id else None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        error = None
        contact_values = None
        if len(username) < 3 or len(username) > 80:
            error = "Логин должен содержать от 3 до 80 символов."
        elif Employee.query.filter(Employee.username == username, Employee.id != current_user.id).first():
            error = "Этот логин уже занят."
        if not error and client_profile:
            try:
                full_name, phone, email = client_service.validate_client_data(
                    request.form.get("full_name"), request.form.get("phone"), request.form.get("email")
                )
                if Client.query.filter(Client.phone == phone, Client.id != client_profile.id).first():
                    raise ValueError("Этот номер телефона уже используется другим клиентом.")
                if email and Client.query.filter(Client.email == email, Client.id != client_profile.id).first():
                    raise ValueError("Этот адрес электронной почты уже используется другим клиентом.")
                contact_values = {"full_name": full_name, "phone": phone, "email": email}
            except ValueError as validation_error:
                error = str(validation_error)
        if error:
            flash(error, "error")
        else:
            old_username = current_user.username
            old_values = {"username": old_username}
            new_values = {"username": username}
            if client_profile:
                old_values["client"] = {
                    "full_name": client_profile.full_name, "phone": client_profile.phone, "email": client_profile.email
                }
                client_profile.full_name = contact_values["full_name"]
                client_profile.phone = contact_values["phone"]
                client_profile.email = contact_values["email"]
                new_values["client"] = contact_values
            current_user.username = username
            if old_username != username:
                ActionLog.query.filter_by(actor=old_username).update({"actor": username}, synchronize_session=False)
            db.session.commit()
            _audit("profile_update", "employee", current_user.id, old_values=old_values, new_values=new_values)
            flash("Профиль обновлён.", "success")
            return redirect(url_for("web.profile"))
    return render_template("profile.html", client_profile=client_profile)



@bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "creation_lock":
            if current_user.role != "main_admin":
                abort(403)
            session["lock_account_creation"] = request.form.get("lock_account_creation") == "on"
            flash("Настройка защиты создания учётных записей сохранена.", "success")
        elif action == "change_password":
            current_password = request.form.get("current_password", "")
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            if not check_password_hash(current_user.password_hash, current_password):
                flash("Текущий пароль указан неверно.", "error")
            elif not _password_is_valid(new_password):
                flash(_password_validation_message(), "error")
            elif new_password != confirm_password:
                flash("Новый пароль и подтверждение не совпадают.", "error")
            else:
                current_user.password_hash = generate_password_hash(new_password)
                db.session.commit()
                _audit("password_change", "employee", current_user.id, new_values={"password_changed": True})
                flash("Пароль успешно изменён.", "success")
        return redirect(url_for("web.settings"))
    return render_template("settings.html", lock_account_creation=session.get("lock_account_creation", True))


@bp.route("/staff", methods=["GET", "POST"])
@login_required
def staff():
    if current_user.role != "main_admin":
        abort(403)
    if request.method == "POST":
        if session.get("lock_account_creation", True):
            flash("Создание учётных записей заблокировано в настройках. Сначала разрешите его там.", "error")
            return redirect(url_for("web.staff"))

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        client_id = request.form.get("client_id", "").strip()
        trainer_id = request.form.get("trainer_id", "").strip()
        if len(username) < 3 or not _password_is_valid(password) or role not in {"admin", "trainer", "visitor"}:
            flash("Логин — от 3 символов. " + _password_validation_message() + " Выберите допустимую роль.", "error")
        elif Employee.query.filter_by(username=username).first():
            flash("Пользователь с таким логином уже существует.", "error")
        elif role == "visitor" and client_id and not client_id.isdigit():
            flash("Выберите корректного клиента.", "error")
        elif role == "trainer" and trainer_id and not trainer_id.isdigit():
            flash("Выберите корректного тренера.", "error")
        elif role == "visitor" and client_id and db.session.get(Client, int(client_id)) is None:
            flash("Выбранный клиент не найден.", "error")
        elif role == "trainer" and trainer_id and db.session.get(Trainer, int(trainer_id)) is None:
            flash("Выбранный тренер не найден.", "error")
        elif role == "visitor" and client_id and Employee.query.filter_by(client_id=int(client_id)).first():
            flash("К этому клиенту уже привязана учётная запись.", "error")
        elif role == "trainer" and trainer_id and Employee.query.filter_by(trainer_id=int(trainer_id)).first():
            flash("К этому тренеру уже привязана учётная запись.", "error")
        else:
            employee = Employee(username=username, password_hash=generate_password_hash(password), role=role,
                client_id=int(client_id) if role == "visitor" and client_id else None,
                trainer_id=int(trainer_id) if role == "trainer" and trainer_id else None)
            db.session.add(employee)
            db.session.commit()
            _audit("create", "employee", employee.id, new_values={"username": username, "role": role,
                "client_id": employee.client_id, "trainer_id": employee.trainer_id})
            flash("Учётная запись создана.", "success")
            return redirect(url_for("web.staff"))
    search = request.args.get("q", "").strip()
    role_filter = request.args.get("role", "").strip()
    status_filter = request.args.get("status", "").strip()
    statement = Employee.query
    if search:
        statement = statement.filter(Employee.username.ilike(f"%{search}%"))
    if role_filter in ROLE_LABELS:
        statement = statement.filter(Employee.role == role_filter)
    if status_filter == "active":
        statement = statement.filter(Employee.is_active.is_(True))
    elif status_filter == "blocked":
        statement = statement.filter(Employee.is_active.is_(False))
    employees = statement.order_by(Employee.id).all()
    stats = {
        "total": Employee.query.count(),
        "active": Employee.query.filter_by(is_active=True).count(),
        "blocked": Employee.query.filter_by(is_active=False).count(),
        "admins": Employee.query.filter(Employee.role.in_(["main_admin", "admin"]), Employee.is_active.is_(True)).count(),
    }
    return render_template("staff.html", employees=employees, role_labels=ROLE_LABELS, filters=request.args, stats=stats,
        clients=Client.query.order_by(Client.full_name).all(), trainers=Trainer.query.order_by(Trainer.full_name).all())


@bp.post("/staff/<int:employee_id>/role")
@login_required
def update_staff_role(employee_id):
    if current_user.role != "main_admin":
        abort(403)
    employee = db.get_or_404(Employee, employee_id)
    role = request.form.get("role", "")
    client_id = request.form.get("client_id", "").strip()
    trainer_id = request.form.get("trainer_id", "").strip()
    if employee.id == current_user.id:
        flash("Нельзя менять собственную роль.", "error")
    elif session.get("lock_account_creation", True):
        flash("Изменение ролей заблокировано в настройках.", "error")
    elif role not in {"main_admin", "admin", "trainer", "visitor"}:
        flash("Неизвестная роль.", "error")
    elif employee.is_active and employee.role == "main_admin" and role != "main_admin" and Employee.query.filter_by(role="main_admin", is_active=True).count() <= 1:
        flash("Нельзя убрать роль у последнего активного главного администратора.", "error")
    elif role == "visitor" and client_id and (not client_id.isdigit() or (client_id.isdigit() and (db.session.get(Client, int(client_id)) is None or Employee.query.filter(Employee.client_id == int(client_id), Employee.id != employee.id).first()))):
        flash("Клиент указан неверно или уже связан с другой учётной записью.", "error")
    elif role == "trainer" and trainer_id and (not trainer_id.isdigit() or (trainer_id.isdigit() and (db.session.get(Trainer, int(trainer_id)) is None or Employee.query.filter(Employee.trainer_id == int(trainer_id), Employee.id != employee.id).first()))):
        flash("Тренер указан неверно или уже связан с другой учётной записью.", "error")
    else:
        old_role = employee.role
        employee.role = role
        employee.client_id = int(client_id) if role == "visitor" and client_id else None
        employee.trainer_id = int(trainer_id) if role == "trainer" and trainer_id else None
        notify_user(employee.id, "role_changed", "Изменена роль учётной записи", f"Ваша роль изменена: {ROLE_LABELS.get(old_role, 'Другая роль')} → {ROLE_LABELS.get(role, 'Другая роль')}.")
        db.session.commit()
        _audit("role_change", "employee", employee.id, old_values={"role": old_role}, new_values={"role": role})
        flash("Роль пользователя обновлена.", "success")
    return redirect(url_for("web.staff"))


@bp.post("/staff/<int:employee_id>/status")
@login_required
def toggle_staff_status(employee_id):
    if current_user.role != "main_admin":
        abort(403)
    employee = db.get_or_404(Employee, employee_id)
    if employee.id == current_user.id:
        flash("Нельзя отключить собственную учётную запись.", "error")
    elif employee.is_active and employee.role == "main_admin" and Employee.query.filter_by(role="main_admin", is_active=True).count() <= 1:
        flash("Нельзя отключить последнего активного главного администратора.", "error")
    else:
        old_status = employee.is_active
        employee.is_active = not employee.is_active
        if employee.is_active:
            notify_user(employee.id, "account_unblocked", "Учётная запись разблокирована", "Администратор восстановил доступ к вашей учётной записи.")
        else:
            notify_user(employee.id, "account_blocked", "Учётная запись заблокирована", "Доступ к вашей учётной записи отключён администратором.")
        db.session.commit()
        _audit("account_status_change", "employee", employee.id,
               old_values={"is_active": old_status}, new_values={"is_active": employee.is_active})
        flash("Учётная запись включена." if employee.is_active else "Учётная запись отключена.", "success")
    return redirect(url_for("web.staff"))


@bp.post("/staff/<int:employee_id>/delete")
@login_required
def delete_staff_user(employee_id):
    if current_user.role != "main_admin":
        abort(403)
    employee = db.get_or_404(Employee, employee_id)
    if employee.id == current_user.id:
        flash("Нельзя удалить собственную учётную запись.", "error")
    elif employee.role == "main_admin" and employee.is_active and Employee.query.filter_by(
        role="main_admin", is_active=True
    ).count() <= 1:
        flash("Нельзя удалить последнего активного главного администратора.", "error")
    else:
        username = employee.username
        role = employee.role
        # Keep attendance history valid and retain the audit trail when its author is removed.
        Attendance.query.filter_by(recorded_by=employee.id).update(
            {Attendance.recorded_by: current_user.id}, synchronize_session=False
        )
        Notification.query.filter_by(recipient_id=employee.id).delete(synchronize_session=False)
        db.session.delete(employee)
        db.session.commit()
        _audit("delete", "employee", employee_id, old_values={"username": username, "role": role})
        flash(f"Учётная запись «{username}» удалена.", "success")
    return redirect(url_for("web.staff"))


@bp.get("/staff/<int:employee_id>/activity")
@login_required
def staff_activity(employee_id):
    if current_user.role != "main_admin":
        abort(403)
    employee = db.get_or_404(Employee, employee_id)
    entries = ActionLog.query.filter_by(actor=employee.username).order_by(ActionLog.occurred_at.desc()).limit(200).all()
    return render_template("user_activity.html", employee=employee, entries=[_audit_display(item) for item in entries])


def _audit_display(item):
    """Преобразовать внутренние коды журнала в понятные подписи."""
    import ast
    import json

    actions = {
        "login": "Вход в систему",
        "logout": "Выход из системы",
        "register": "Регистрация учётной записи",
        "create": "Добавление",
        "create_or_reactivate": "Запись на тренировку",
        "update": "Изменение данных",
        "delete": "Удаление",
        "cancel": "Отмена записи",
        "mark_attendance": "Отметка посещения",
        "role_change": "Изменение роли",
        "account_status_change": "Изменение доступа",
        "profile_update": "Изменение профиля",
        "password_change": "Смена пароля",
        "export": "Выгрузка данных",
        "notifications_read_all": "Прочтение уведомлений",
        "visitor_booking_create": "Запись на тренировку",
        "visitor_booking_cancel": "Отмена записи",
        "backup_create": "Создание резервной копии",
        "backup_restore": "Восстановление из копии",
        "archive": "Перемещение клиента в архив",
        "restore": "Восстановление клиента из архива",
        "freeze": "Заморозка абонемента",
        "import": "Загрузка списка клиентов",
        "bulk_cancel": "Массовая отмена записей",
        "bulk_present": "Массовая отметка присутствия",
        "bulk_absent": "Массовая отметка отсутствия",
    }
    entities = {
        "employee": "Учётная запись",
        "client": "Клиент",
        "trainer": "Тренер",
        "subscription": "Абонемент",
        "booking": "Запись на тренировку",
        "training": "Тренировка",
        "notification": "Уведомление",
        "database": "База данных",
        "analytics": "Отчёт",
        "action_log": "Журнал действий",
    }
    keys = {
        "username": "Логин",
        "role": "Роль",
        "client_id": "Номер клиента",
        "trainer_id": "Номер тренера",
        "is_active": "Доступ к учётной записи",
        "visit_limit": "Лимит посещений",
        "visits_used": "Использовано посещений",
        "capacity": "Количество мест",
        "duration_minutes": "Длительность, минут",
        "password_changed": "Пароль изменён",
        "full_name": "ФИО",
        "phone": "Телефон",
        "email": "Электронная почта",
        "specialization": "Специализация",
        "plan_name": "Название абонемента",
        "start_date": "Дата начала",
        "end_date": "Дата окончания",
        "date_from": "Начало периода",
        "date_to": "Конец периода",
        "exported_rows": "Количество выгруженных записей",
        "format": "Формат файла",
        "filename": "Название файла", "created_at": "Дата создания", "restored": "Восстановление выполнено",
        "status": "Статус",
        "training_id": "Номер тренировки",
        "subscription_id": "Номер абонемента",
        "error": "Причина ошибки",
        "filters": "Применённые фильтры", "q": "Поисковый запрос", "entity_type": "Раздел",
        "action": "Действие", "result": "Результат", "sort": "Сортировка",
        "freeze_id": "Номер заморозки",
        "extended_end_date": "Новая дата окончания абонемента",
        "archived_at": "Дата архивации",
        "archived_by": "Кто переместил в архив",
        "state": "Состояние",
        "created": "Добавлено клиентов",
        "rejected": "Отклонено строк",
        "operation": "Выполненное действие",
    }
    roles = {
        "main_admin": "Главный администратор",
        "admin": "Администратор",
        "trainer": "Тренер",
        "visitor": "Посетитель",
    }
    status_labels = {
        "employee": {"active": "Активна", "blocked": "Заблокирована"},
        "booking": {"active": "Активна", "cancelled": "Отменена", "attended": "Посещена", "missed": "Неявка"},
        "subscription": {"active": "Действует", "frozen": "Заморожен", "expired": "Истёк", "cancelled": "Отменён"},
        "attendance": {"present": "Присутствовал", "late": "Опоздал", "absent": "Отсутствовал"},
        "freeze": {"active": "Действует", "completed": "Завершена", "cancelled": "Отменена"},
        "notification": {"read": "Прочитано", "unread": "Не прочитано"},
    }

    def readable_value(key, value):
        if value is None:
            return "Не указано"
        if isinstance(value, bool):
            return "Да" if value else "Нет"
        if key == "filename":
            return "Резервная копия" if str(value).startswith("fitnessclub_") else "Файл"
        if key == "role":
            return roles.get(str(value), "Другая роль")
        if key == "format":
            return {"csv": "Текстовая таблица", "xlsx": "Таблица Excel"}.get(str(value), "Другой формат")
        if key == "result":
            return {"success": "Успешно", "error": "Ошибка", "partial": "Частично выполнено"}.get(str(value), "Неизвестный результат")
        if key == "status":
            labels = status_labels.get(item.entity_type, {})
            if value in labels:
                return labels[value]
            for fallback_labels in status_labels.values():
                if value in fallback_labels:
                    return fallback_labels[value]
            return "Неизвестный статус"
        if key == "operation":
            return {
                "cancel": "Отмена записей",
                "present": "Отметка присутствия",
                "absent": "Отметка отсутствия",
            }.get(str(value), "Другое действие")
        if isinstance(value, dict):
            return ", ".join(
                f"{keys.get(k, 'Дополнительные сведения')}: {readable_value(k, v)}"
                for k, v in value.items()
            )
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"none", "null", "undefined", "traceback", "internal server error", "validation error"}:
                return "Подробности недоступны"
            if value.isidentifier() and value.islower():
                return "Другое значение"
            if any(token in lowered for token in ("traceback", "sqlalchemy", "integrityerror", "operationalerror", "internal server error", "internalservererror", "validationerror", "valueerror", "keyerror", "typeerror", "attributeerror")):
                return "Техническая ошибка. Подробности скрыты."
        return str(value)

    def details(raw):
        if not raw:
            return "—"
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            try:
                data = ast.literal_eval(raw) if isinstance(raw, str) else raw
            except (ValueError, SyntaxError):
                return "Подробности недоступны"
        if isinstance(data, dict):
            return "; ".join(
                f"{keys.get(key, 'Дополнительные сведения')}: {readable_value(key, value)}"
                for key, value in data.items()
            ) or "—"
        if isinstance(data, (list, tuple)):
            rows = []
            for entry in data:
                if isinstance(entry, (list, tuple)) and len(entry) >= 3:
                    number, succeeded, reason = entry[:3]
                    outcome = "Выполнено" if succeeded else "Отклонено"
                    rows.append(f"Запись №{number}: {outcome} — {reason}")
                else:
                    rows.append(readable_value("details", entry))
            return "; ".join(rows) if rows else "—"
        return readable_value("details", data)

    result_labels = {
        "success": "Успешно",
        "error": "Ошибка",
        "partial": "Частично выполнено",
    }
    return {
        "date": item.occurred_at.strftime("%d.%m.%Y %H:%M:%S"),
        "action": actions.get(item.action, "Другое действие"),
        "entity": entities.get(item.entity_type, "Другой раздел"),
        "entity_id": item.entity_id or "—",
        "result": result_labels.get(item.result, "Неизвестный результат"),
        "actor": item.actor,
        "details": details(item.new_values or item.old_values),
        "old_details": details(item.old_values),
        "new_details": details(item.new_values),
    }


def _audit_filter_labels(values, kind):
    labels = {
        "action": {
            "login": "Вход в систему",
            "logout": "Выход из системы",
            "register": "Регистрация учётной записи",
            "create": "Добавление",
            "create_or_reactivate": "Запись на тренировку",
            "update": "Изменение данных",
            "delete": "Удаление",
            "cancel": "Отмена записи",
            "mark_attendance": "Отметка посещения",
            "role_change": "Изменение роли",
            "account_status_change": "Изменение доступа",
            "profile_update": "Изменение профиля",
            "password_change": "Смена пароля",
            "export": "Выгрузка данных",
            "notifications_read_all": "Прочтение уведомлений",
            "visitor_booking_create": "Запись на тренировку",
            "visitor_booking_cancel": "Отмена записи",
            "backup_create": "Создание резервной копии",
            "backup_restore": "Восстановление из копии",
            "archive": "Перемещение клиента в архив",
            "restore": "Восстановление клиента из архива",
            "freeze": "Заморозка абонемента",
            "import": "Загрузка списка клиентов",
            "bulk_cancel": "Массовая отмена записей",
            "bulk_present": "Массовая отметка присутствия",
            "bulk_absent": "Массовая отметка отсутствия",
        },
        "entity": {
            "employee": "Учётная запись",
            "client": "Клиент",
            "trainer": "Тренер",
            "subscription": "Абонемент",
            "booking": "Запись на тренировку",
            "training": "Тренировка",
            "notification": "Уведомление",
            "database": "База данных",
            "analytics": "Отчёт",
            "action_log": "Журнал действий",
        },
    }
    return [(value, labels[kind].get(value, "Другое действие" if kind == "action" else "Другой раздел")) for value in values]


def _audit(action, entity_type, entity_id=None, result="success", old_values=None, new_values=None):
    actor = current_user.username if current_user.is_authenticated else "Гость"
    record_action(action, entity_type, entity_id, result, old_values, new_values, actor=actor)
    db.session.commit()


def _csv_response(filename, headers, rows):
    def safe_cell(value):
        if isinstance(value, str):
            first = value.lstrip(" \t\r\n")[:1]
            if first in {"=", "+", "-", "@"} or value.startswith(("\t", "\r", "\n")):
                return "'" + value
        return value

    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow([safe_cell(value) for value in headers])
    writer.writerows([[safe_cell(value) for value in row] for row in rows])
    data = io.BytesIO(stream.getvalue().encode("utf-8-sig"))
    return Response(
        data.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



# Route handlers register themselves on the shared "web" blueprint.
from app.route_handlers import clients, trainers, operations, reports, notifications, data_tools, trainer_sessions  # noqa: E402,F401
