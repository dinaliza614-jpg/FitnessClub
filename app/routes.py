from datetime import date, time
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from app import db
from app import clients as client_service
from app import trainers as trainer_service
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
        try:
            client_service.create_client(
                request.form.get("full_name"),
                request.form.get("phone"),
                request.form.get("email"),
            )
            flash("Клиент добавлен.", "success")
            return redirect(url_for("web.clients"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
        except IntegrityError:
            db.session.rollback()
            flash("Клиент с такими контактными данными уже существует.", "error")
    query = request.args.get("q", "")
    return render_template("clients.html", clients=client_service.search_clients(query), query=query)


@bp.route("/clients/<int:client_id>/edit", methods=["GET", "POST"])
def edit_client(client_id):
    client = db.get_or_404(Client, client_id)
    if request.method == "POST":
        try:
            client_service.update_client(
                client,
                request.form.get("full_name"),
                request.form.get("phone"),
                request.form.get("email"),
            )
            flash("Данные клиента обновлены.", "success")
            return redirect(url_for("web.clients"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
        except IntegrityError:
            db.session.rollback()
            flash("Клиент с такими контактными данными уже существует.", "error")
    return render_template("edit_client.html", client=client)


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
        try:
            trainer_service.create_trainer(
                request.form.get("full_name"),
                request.form.get("specialization"),
            )
            flash("Тренер добавлен.", "success")
            return redirect(url_for("web.trainers"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
    query = request.args.get("q", "")
    return render_template("trainers.html", trainers=trainer_service.search_trainers(query), query=query)


@bp.route("/trainers/<int:trainer_id>/edit", methods=["GET", "POST"])
def edit_trainer(trainer_id):
    trainer = db.get_or_404(Trainer, trainer_id)
    if request.method == "POST":
        try:
            trainer_service.update_trainer(
                trainer,
                request.form.get("full_name"),
                request.form.get("specialization"),
            )
            flash("Данные тренера обновлены.", "success")
            return redirect(url_for("web.trainers"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
    return render_template("edit_trainer.html", trainer=trainer)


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
            existing_booking = Booking.query.filter_by(client_id=client.id, training_id=training.id).first()
            if existing_booking and existing_booking.status != "cancelled":
                raise ValueError("Клиент уже записан на эту тренировку.")
            occupied = Booking.query.filter_by(training_id=training.id, status="active").count()
            if occupied >= training.capacity:
                raise ValueError("Свободных мест нет.")
            if existing_booking:
                existing_booking.subscription_id = subscription.id
                existing_booking.status = "active"
                existing_booking.attendance = None
            else:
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
                raise ValueError("Выберите корректный статус посещения.")
            if booking.status == "cancelled":
                raise ValueError("Нельзя отметить посещение отменённой записи.")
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
