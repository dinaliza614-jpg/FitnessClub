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
from app.modules.analytics import build_analytics
from app.modules.audit import record_action
from app.models import ActionLog, Attendance, Booking, Client, Employee, Subscription, Trainer, Training
from app.modules.queries import training_query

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


@bp.get("/")
def dashboard():
    return render_template(
        "dashboard.html",
        clients_count=Client.query.count(),
        trainers_count=Trainer.query.count(),
        subscriptions_count=Subscription.query.count(),
        trainings_count=Training.query.count(),
        bookings_count=Booking.query.count(),
    )


@bp.route("/clients", methods=["GET", "POST"])
def clients():
    if request.method == "POST":
        try:
            created = client_service.create_client(
                request.form.get("full_name"), request.form.get("phone"), request.form.get("email")
            )
            _audit("create", "client", created.id, new_values={
                "full_name": created.full_name, "phone": created.phone, "email": created.email
            })
            flash("Клиент добавлен.", "success")
            return redirect(url_for("web.clients"))
        except (ValueError, IntegrityError) as error:
            db.session.rollback()
            _audit("create", "client", result="error", new_values={"error": str(error)})
            flash(str(error) if isinstance(error, ValueError) else "Клиент с такими контактными данными уже существует.", "error")
    query = request.args.get("q", "")
    return render_template("clients.html", clients=client_service.search_clients(query), query=query)


@bp.route("/clients/<int:client_id>/edit", methods=["GET", "POST"])
def edit_client(client_id):
    client = db.get_or_404(Client, client_id)
    if request.method == "POST":
        old = {"full_name": client.full_name, "phone": client.phone, "email": client.email}
        try:
            client_service.update_client(client, request.form.get("full_name"),
                                         request.form.get("phone"), request.form.get("email"))
            new = {"full_name": client.full_name, "phone": client.phone, "email": client.email}
            _audit("update", "client", client.id, old_values=old, new_values=new)
            flash("Данные клиента обновлены.", "success")
            return redirect(url_for("web.clients"))
        except (ValueError, IntegrityError) as error:
            db.session.rollback()
            _audit("update", "client", client.id, "error", old_values=old, new_values={"error": str(error)})
            flash(str(error) if isinstance(error, ValueError) else "Клиент с такими контактными данными уже существует.", "error")
    return render_template("edit_client.html", client=client)


@bp.post("/clients/<int:client_id>/delete")
def delete_client(client_id):
    client = db.get_or_404(Client, client_id)
    if client.bookings or client.subscriptions:
        _audit("delete", "client", client.id, "error", old_values={"full_name": client.full_name})
        flash("Нельзя удалить клиента с абонементами или записями.", "error")
    else:
        old = {"full_name": client.full_name, "phone": client.phone}
        db.session.delete(client)
        db.session.commit()
        _audit("delete", "client", client_id, old_values=old)
        flash("Клиент удалён.", "success")
    return redirect(url_for("web.clients"))


@bp.route("/trainers", methods=["GET", "POST"])
def trainers():
    if request.method == "POST":
        try:
            created = trainer_service.create_trainer(request.form.get("full_name"), request.form.get("specialization"))
            _audit("create", "trainer", created.id, new_values={"full_name": created.full_name, "specialization": created.specialization})
            flash("Тренер добавлен.", "success")
            return redirect(url_for("web.trainers"))
        except ValueError as error:
            db.session.rollback()
            _audit("create", "trainer", result="error", new_values={"error": str(error)})
            flash(str(error), "error")
    query = request.args.get("q", "")
    return render_template("trainers.html", trainers=trainer_service.search_trainers(query), query=query)


@bp.route("/trainers/<int:trainer_id>/edit", methods=["GET", "POST"])
def edit_trainer(trainer_id):
    trainer = db.get_or_404(Trainer, trainer_id)
    if request.method == "POST":
        old = {"full_name": trainer.full_name, "specialization": trainer.specialization}
        try:
            trainer_service.update_trainer(trainer, request.form.get("full_name"), request.form.get("specialization"))
            _audit("update", "trainer", trainer.id, old_values=old,
                   new_values={"full_name": trainer.full_name, "specialization": trainer.specialization})
            flash("Данные тренера обновлены.", "success")
            return redirect(url_for("web.trainers"))
        except ValueError as error:
            db.session.rollback()
            _audit("update", "trainer", trainer.id, "error", old_values=old, new_values={"error": str(error)})
            flash(str(error), "error")
    return render_template("edit_trainer.html", trainer=trainer)


@bp.post("/trainers/<int:trainer_id>/delete")
def delete_trainer(trainer_id):
    trainer = db.get_or_404(Trainer, trainer_id)
    if trainer.trainings:
        _audit("delete", "trainer", trainer.id, "error", old_values={"full_name": trainer.full_name})
        flash("Нельзя удалить тренера, у которого есть занятия.", "error")
    else:
        old = {"full_name": trainer.full_name, "specialization": trainer.specialization}
        db.session.delete(trainer)
        db.session.commit()
        _audit("delete", "trainer", trainer_id, old_values=old)
        flash("Тренер удалён.", "success")
    return redirect(url_for("web.trainers"))


@bp.route("/subscriptions", methods=["GET", "POST"])
def subscriptions():
    if request.method == "POST":
        try:
            client = db.get_or_404(Client, int(request.form["client_id"]))
            start_date = date.fromisoformat(request.form["start_date"])
            end_date = date.fromisoformat(request.form["end_date"])
            limit_raw = request.form.get("visit_limit", "").strip()
            visit_limit = int(limit_raw) if limit_raw else None
            plan_name = request.form.get("plan_name", "").strip()
            if not plan_name or end_date < start_date or (visit_limit is not None and visit_limit < 1):
                raise ValueError("Проверьте название, даты и лимит посещений.")
            subscription = Subscription(client_id=client.id, plan_name=plan_name, start_date=start_date,
                end_date=end_date, status="active", visit_limit=visit_limit, visits_used=0)
            db.session.add(subscription)
            db.session.commit()
            _audit("create", "subscription", subscription.id, new_values={
                "client_id": client.id, "plan_name": plan_name, "start_date": start_date,
                "end_date": end_date, "visit_limit": visit_limit
            })
            flash("Абонемент добавлен.", "success")
            return redirect(url_for("web.subscriptions"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            _audit("create", "subscription", result="error", new_values={"error": str(error)})
            flash(str(error) or "Проверьте даты, клиента и лимит посещений.", "error")
    return render_template("subscriptions.html",
        subscriptions=Subscription.query.order_by(Subscription.id.desc()).all(),
        clients=Client.query.order_by(Client.full_name).all())


@bp.route("/trainings", methods=["GET", "POST"])
def trainings():
    if request.method == "POST":
        try:
            trainer = db.get_or_404(Trainer, int(request.form["trainer_id"]))
            training_date = date.fromisoformat(request.form["training_date"])
            start_time = time.fromisoformat(request.form["start_time"])
            duration = int(request.form["duration_minutes"])
            capacity = int(request.form["capacity"])
            title = request.form.get("title", "").strip()
            if not title or duration < 1 or capacity < 1:
                raise ValueError("Название, длительность и вместимость должны быть заполнены корректно.")
            training = Training(trainer_id=trainer.id, title=title, training_date=training_date,
                start_time=start_time, duration_minutes=duration, capacity=capacity)
            db.session.add(training)
            db.session.commit()
            _audit("create", "training", training.id, new_values={"title": title, "trainer_id": trainer.id,
                "training_date": training_date, "capacity": capacity})
            flash("Тренировка добавлена.", "success")
            return redirect(url_for("web.trainings"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            _audit("create", "training", result="error", new_values={"error": str(error)})
            flash(str(error) or "Проверьте данные тренировки.", "error")
    try:
        query, sort = training_query(request.args)
        rows = query.all()
        filter_error = None
    except ValueError as error:
        rows, sort, filter_error = [], "date_asc", str(error)
        flash(filter_error, "error")
    return render_template("trainings.html", trainings=rows, trainers=Trainer.query.order_by(Trainer.full_name).all(),
                           filters=request.args, sort=sort, total_count=len(rows), filter_error=filter_error)


@bp.get("/export/trainings.csv")
def export_trainings():
    try:
        query, _sort = training_query(request.args)
        rows = query.all()
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("web.trainings"))
    response = _csv_response("fitnessclub_trainings.csv",
        ["ID", "Название тренировки", "Тренер", "Специализация", "Дата", "Время", "Длительность, мин", "Вместимость"],
        [[t.id, t.title, t.trainer.full_name, t.trainer.specialization or "", t.training_date.strftime("%d.%m.%Y"),
          t.start_time.strftime("%H:%M"), t.duration_minutes, t.capacity] for t in rows])
    _audit("export", "training", new_values={"exported_rows": len(rows), "filters": request.args.to_dict()})
    return response


@bp.route("/bookings", methods=["GET", "POST"])
def bookings():
    if request.method == "POST":
        try:
            client = db.get_or_404(Client, int(request.form["client_id"]))
            subscription = db.get_or_404(Subscription, int(request.form["subscription_id"]))
            training = db.get_or_404(Training, int(request.form["training_id"]))
            if subscription.client_id != client.id or subscription.status != "active":
                raise ValueError("Выберите действующий абонемент выбранного клиента.")
            if not (subscription.start_date <= training.training_date <= subscription.end_date):
                raise ValueError("Дата тренировки не входит в срок абонемента.")
            if subscription.visit_limit is not None and subscription.visits_used >= subscription.visit_limit:
                raise ValueError("Лимит посещений абонемента исчерпан.")
            existing = Booking.query.filter_by(client_id=client.id, training_id=training.id).first()
            if existing and existing.status != "cancelled":
                raise ValueError("Клиент уже записан на эту тренировку.")
            occupied = Booking.query.filter_by(training_id=training.id, status="active").count()
            if occupied >= training.capacity:
                raise ValueError("Свободных мест нет.")
            if existing:
                existing.subscription_id, existing.status = subscription.id, "active"
                booking = existing
            else:
                booking = Booking(client_id=client.id, subscription_id=subscription.id, training_id=training.id)
                db.session.add(booking)
            db.session.commit()
            _audit("create_or_reactivate", "booking", booking.id, new_values={"client_id": client.id, "training_id": training.id})
            flash("Клиент записан на тренировку.", "success")
            return redirect(url_for("web.bookings"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            _audit("create", "booking", result="error", new_values={"error": str(error)})
            flash(str(error) or "Проверьте данные записи.", "error")
    return render_template("bookings.html",
        bookings=Booking.query.order_by(Booking.id.desc()).all(),
        clients=Client.query.order_by(Client.full_name).all(),
        subscriptions=Subscription.query.filter_by(status="active").all(),
        trainings=Training.query.order_by(Training.training_date, Training.start_time).all())


@bp.post("/bookings/<int:booking_id>/cancel")
def cancel_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    old_status = booking.status
    if booking.status == "active":
        booking.status = "cancelled"
        db.session.commit()
        _audit("cancel", "booking", booking.id, old_values={"status": old_status}, new_values={"status": "cancelled"})
        flash("Запись отменена.", "success")
    return redirect(url_for("web.bookings"))


@bp.route("/attendance", methods=["GET", "POST"])
def attendance():
    if request.method == "POST":
        try:
            booking = db.get_or_404(Booking, int(request.form["booking_id"]))
            status = request.form["status"]
            if status not in {"present", "absent", "late"}:
                raise ValueError("Выберите корректный статус посещения.")
            if booking.status == "cancelled":
                raise ValueError("Нельзя отметить посещение отменённой записи.")
            employee = db.session.get(Employee, current_user.id)
            previous_status = booking.attendance.status if booking.attendance else None
            if booking.attendance:
                booking.attendance.status = status
            else:
                db.session.add(Attendance(booking_id=booking.id, status=status, recorded_by=employee.id))
            was_counted, is_counted = previous_status in {"present", "late"}, status in {"present", "late"}
            if is_counted and not was_counted:
                if booking.subscription.visit_limit is not None and booking.subscription.visits_used >= booking.subscription.visit_limit:
                    raise ValueError("Лимит посещений абонемента исчерпан.")
                booking.subscription.visits_used += 1
            elif was_counted and not is_counted:
                booking.subscription.visits_used = max(0, booking.subscription.visits_used - 1)
            booking.status = "attended" if is_counted else "missed"
            db.session.commit()
            _audit("mark_attendance", "booking", booking.id,
                   old_values={"attendance": previous_status}, new_values={"attendance": status})
            flash("Посещение сохранено.", "success")
            return redirect(url_for("web.attendance"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            _audit("mark_attendance", "booking", result="error", new_values={"error": str(error)})
            flash(str(error) or "Не удалось сохранить посещение.", "error")
    return render_template("attendance.html", bookings=Booking.query.order_by(Booking.id.desc()).all())


@bp.get("/analytics")
def analytics():
    today = date.today()
    try:
        date_from = date.fromisoformat(request.args.get("date_from", (today - timedelta(days=30)).isoformat()))
        date_to = date.fromisoformat(request.args.get("date_to", today.isoformat()))
        if date_from > date_to:
            raise ValueError("Начало периода не может быть позже окончания.")
    except ValueError as error:
        flash(str(error) or "Некорректный период.", "error")
        date_from, date_to = today - timedelta(days=30), today
    report = build_analytics(date_from, date_to)
    return render_template("analytics.html", report=report, date_from=date_from.isoformat(), date_to=date_to.isoformat())


@bp.get("/export/analytics.csv")
def export_analytics():
    today = date.today()
    try:
        date_from = date.fromisoformat(request.args.get("date_from", (today - timedelta(days=30)).isoformat()))
        date_to = date.fromisoformat(request.args.get("date_to", today.isoformat()))
        if date_from > date_to:
            raise ValueError("Начало периода не может быть позже окончания.")
    except ValueError as error:
        flash(str(error) or "Некорректный период.", "error")
        return redirect(url_for("web.analytics"))
    report = build_analytics(date_from, date_to)
    rows = [
        ["Период", f"{date_from:%d.%m.%Y} — {date_to:%d.%m.%Y}"],
        ["Показатель", "Значение"],
        ["Тренировок", report["trainings_count"]],
        ["Записей", report["bookings_count"]],
        ["Активных записей", report["active_bookings"]],
        ["Уникальных клиентов", report["clients_count"]],
        ["Посещено (включая опоздания)", report["attended_count"]],
        ["Отсутствий", report["absent_count"]],
        ["Загрузка мест, %", report["occupancy_percent"]],
        [],
        ["Категория тренировок", "Количество записей"],
        *report["category_rows"],
        [],
        ["Статус посещения", "Количество"],
        *report["status_rows"],
    ]
    response = _csv_response("fitnessclub_analytics.csv", ["Показатель", "Значение"], rows)
    _audit("export", "analytics", new_values={"date_from": date_from, "date_to": date_to})
    return response


@bp.get("/logs")
def logs():
    statement = ActionLog.query
    action = request.args.get("action", "").strip()
    entity_type = request.args.get("entity_type", "").strip()
    result = request.args.get("result", "").strip()
    if action:
        statement = statement.filter(ActionLog.action == action)
    if entity_type:
        statement = statement.filter(ActionLog.entity_type == entity_type)
    if result in {"success", "error"}:
        statement = statement.filter(ActionLog.result == result)
    entries = statement.order_by(ActionLog.occurred_at.desc(), ActionLog.id.desc()).limit(500).all()
    return render_template("logs.html", entries=entries, filters=request.args,
        actions=[item[0] for item in db.session.query(ActionLog.action).distinct().order_by(ActionLog.action).all()],
        entity_types=[item[0] for item in db.session.query(ActionLog.entity_type).distinct().order_by(ActionLog.entity_type).all()])
