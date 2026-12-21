from datetime import date, time
from flask import Blueprint, flash, redirect, render_template, request, url_for

from app import db
from app.models import Attendance, Booking, Client, Employee, Subscription, Trainer, Training

bp = Blueprint("web", __name__)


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
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip() or None
        if not full_name or not phone:
            flash("Заполните ФИО и телефон.", "error")
        elif Client.query.filter_by(phone=phone).first():
            flash("Клиент с таким телефоном уже существует.", "error")
        else:
            db.session.add(Client(full_name=full_name, phone=phone, email=email))
            db.session.commit()
            flash("Клиент добавлен.", "success")
            return redirect(url_for("web.clients"))
    return render_template("clients.html", clients=Client.query.order_by(Client.id.desc()).all())


@bp.post("/clients/<int:client_id>/delete")
def delete_client(client_id):
    client = db.get_or_404(Client, client_id)
    if client.bookings or client.subscriptions:
        flash("Нельзя удалить клиента с абонементами или записями.", "error")
    else:
        db.session.delete(client)
        db.session.commit()
        flash("Клиент удалён.", "success")
    return redirect(url_for("web.clients"))


@bp.route("/trainers", methods=["GET", "POST"])
def trainers():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        specialization = request.form.get("specialization", "").strip() or None
        if not full_name:
            flash("Укажите ФИО тренера.", "error")
        else:
            db.session.add(Trainer(full_name=full_name, specialization=specialization))
            db.session.commit()
            flash("Тренер добавлен.", "success")
            return redirect(url_for("web.trainers"))
    return render_template("trainers.html", trainers=Trainer.query.order_by(Trainer.id.desc()).all())


@bp.post("/trainers/<int:trainer_id>/delete")
def delete_trainer(trainer_id):
    trainer = db.get_or_404(Trainer, trainer_id)
    if trainer.trainings:
        flash("Нельзя удалить тренера, у которого есть занятия.", "error")
    else:
        db.session.delete(trainer)
        db.session.commit()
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
            if end_date < start_date or (visit_limit is not None and visit_limit < 1):
                raise ValueError
            db.session.add(Subscription(
                client_id=client.id,
                plan_name=request.form.get("plan_name", "").strip() or "Стандартный",
                start_date=start_date,
                end_date=end_date,
                status="active",
                visit_limit=visit_limit,
                visits_used=0,
            ))
            db.session.commit()
            flash("Абонемент добавлен.", "success")
            return redirect(url_for("web.subscriptions"))
        except (ValueError, KeyError):
            db.session.rollback()
            flash("Проверьте даты, клиента и лимит посещений.", "error")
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
                raise ValueError
            db.session.add(Training(trainer_id=trainer.id, title=title,
                training_date=training_date, start_time=start_time,
                duration_minutes=duration, capacity=capacity))
            db.session.commit()
            flash("Тренировка добавлена.", "success")
            return redirect(url_for("web.trainings"))
        except (ValueError, KeyError):
            db.session.rollback()
            flash("Проверьте данные тренировки.", "error")
    return render_template("trainings.html",
        trainings=Training.query.order_by(Training.training_date, Training.start_time).all(),
        trainers=Trainer.query.order_by(Trainer.full_name).all())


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
            if Booking.query.filter_by(client_id=client.id, training_id=training.id).first():
                raise ValueError("Клиент уже записан на эту тренировку.")
            occupied = Booking.query.filter_by(training_id=training.id, status="active").count()
            if occupied >= training.capacity:
                raise ValueError("Свободных мест нет.")
            db.session.add(Booking(client_id=client.id, subscription_id=subscription.id, training_id=training.id))
            db.session.commit()
            flash("Клиент записан на тренировку.", "success")
            return redirect(url_for("web.bookings"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            flash(str(error) or "Проверьте данные записи.", "error")
    return render_template("bookings.html",
        bookings=Booking.query.order_by(Booking.id.desc()).all(),
        clients=Client.query.order_by(Client.full_name).all(),
        subscriptions=Subscription.query.filter_by(status="active").all(),
        trainings=Training.query.order_by(Training.training_date, Training.start_time).all())


@bp.post("/bookings/<int:booking_id>/cancel")
def cancel_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.status == "active":
        booking.status = "cancelled"
        db.session.commit()
        flash("Запись отменена.", "success")
    return redirect(url_for("web.bookings"))


@bp.route("/attendance", methods=["GET", "POST"])
def attendance():
    if request.method == "POST":
        try:
            booking = db.get_or_404(Booking, int(request.form["booking_id"]))
            status = request.form["status"]
            if status not in {"present", "absent", "late"}:
                raise ValueError
            employee = Employee.query.filter_by(username="local-admin").first()
            if employee is None:
                employee = Employee(username="local-admin", password_hash="local-development")
                db.session.add(employee)
                db.session.flush()
            previous_status = booking.attendance.status if booking.attendance else None
            if booking.attendance:
                booking.attendance.status = status
            else:
                db.session.add(Attendance(booking_id=booking.id, status=status, recorded_by=employee.id))
            was_counted = previous_status in {"present", "late"}
            is_counted = status in {"present", "late"}
            if is_counted and not was_counted:
                if booking.subscription.visit_limit is not None and booking.subscription.visits_used >= booking.subscription.visit_limit:
                    raise ValueError("Лимит посещений абонемента исчерпан.")
                booking.subscription.visits_used += 1
            elif was_counted and not is_counted:
                booking.subscription.visits_used = max(0, booking.subscription.visits_used - 1)
            booking.status = "attended" if is_counted else "missed"
            db.session.commit()
            flash("Посещение сохранено.", "success")
            return redirect(url_for("web.attendance"))
        except (ValueError, KeyError):
            db.session.rollback()
            flash("Не удалось сохранить посещение.", "error")
    return render_template("attendance.html", bookings=Booking.query.order_by(Booking.id.desc()).all())
