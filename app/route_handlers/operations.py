"""HTTP routes for subscriptions, training, bookings and attendance."""
from datetime import date, time
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user
from app import db
from app.models import Attendance, Booking, Client, Employee, Subscription, Trainer, Training
from app.modules.attendance import mark_attendance, visit_counter_delta
from app.modules.bookings import validate_booking
from app.modules.freezes import create_subscription_freeze
from app.modules.queries import training_query
from app.modules.trainers import ensure_trainer_available
from app.routes import bp, _audit, _csv_response
from app.modules.xlsx_export import xlsx_response
from app.modules.notifications import notify_user

@bp.route("/subscriptions", methods=["GET", "POST"])
def subscriptions():
    if request.method == "POST":
        try:
            client = db.get_or_404(Client, int(request.form["client_id"]))
            if client.archive_record:
                raise ValueError("Нельзя оформить абонемент архивному клиенту. Сначала восстановите карточку.")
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
            message = str(error) if isinstance(error, ValueError) else "Проверьте заполнение всех полей абонемента."
            _audit("create", "subscription", result="error", new_values={"error": message})
            flash(message or "Проверьте даты, клиента и лимит посещений.", "error")
    return render_template("subscriptions.html",
        subscriptions=Subscription.query.order_by(Subscription.id.desc()).all(),
        clients=Client.query.filter(~Client.archive_record.has()).order_by(Client.full_name).all())


@bp.post("/subscriptions/<int:subscription_id>/freeze")
def freeze_subscription(subscription_id):
    subscription = db.get_or_404(Subscription, subscription_id)
    try:
        freeze_start = date.fromisoformat(request.form["start_date"])
        freeze_end = date.fromisoformat(request.form["end_date"])
        freeze = create_subscription_freeze(subscription, freeze_start, freeze_end)
        _audit("freeze", "subscription", subscription.id, new_values={
            "freeze_id": freeze.id,
            "start_date": freeze_start,
            "end_date": freeze_end,
            "extended_end_date": subscription.end_date,
        })
        flash("Заморозка оформлена, срок абонемента продлён.", "success")
    except (ValueError, KeyError) as error:
        db.session.rollback()
        message = str(error) if isinstance(error, ValueError) else "Проверьте заполнение дат заморозки."
        flash(message or "Проверьте даты заморозки.", "error")
    return redirect(url_for("web.subscriptions"))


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
            ensure_trainer_available(trainer.id, training_date, start_time, duration)
            training = Training(trainer_id=trainer.id, title=title, training_date=training_date,
                start_time=start_time, duration_minutes=duration, capacity=capacity)
            db.session.add(training)
            db.session.commit()
            trainer_account = Employee.query.filter_by(trainer_id=trainer.id, is_active=True).first()
            if trainer_account:
                notify_user(trainer_account.id, "training_assigned", "Назначено занятие",
                    f"Вам назначено занятие «{title}» на {training_date:%d.%m.%Y} в {start_time:%H:%M}.")
                db.session.commit()
            _audit("create", "training", training.id, new_values={"title": title, "trainer_id": trainer.id,
                "training_date": training_date, "capacity": capacity})
            flash("Тренировка добавлена.", "success")
            return redirect(url_for("web.trainings"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            message = str(error) if isinstance(error, ValueError) else "Проверьте заполнение всех полей тренировки."
            _audit("create", "training", result="error", new_values={"error": message})
            flash(message or "Проверьте данные тренировки.", "error")
    try:
        query, sort = training_query(request.args)
        if current_user.role == "trainer":
            query = query.filter(Training.trainer_id == current_user.trainer_id) if current_user.trainer_id else query.filter(Training.id == -1)
        elif current_user.role == "visitor":
            query = query.filter(Training.training_date >= date.today())
        rows = query.all()
        filter_error = None
    except ValueError as error:
        rows, sort, filter_error = [], "date_asc", str(error)
        flash(filter_error, "error")
    visitor_subscriptions = []
    visitor_booked_ids = set()
    if current_user.role == "visitor" and current_user.client_id:
        visitor_subscriptions = Subscription.query.filter_by(
            client_id=current_user.client_id, status="active"
        ).order_by(Subscription.end_date).all()
        visitor_booked_ids = {
            item.training_id for item in Booking.query.filter_by(
                client_id=current_user.client_id, status="active"
            ).all()
        }
    return render_template("trainings.html", trainings=rows, trainers=Trainer.query.order_by(Trainer.full_name).all(),
                           filters=request.args, sort=sort, total_count=len(rows), filter_error=filter_error,
                           visitor_subscriptions=visitor_subscriptions, visitor_booked_ids=visitor_booked_ids)


@bp.get("/export/trainings.csv")
def export_trainings():
    try:
        query, _sort = training_query(request.args)
        rows = query.all()
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("web.trainings"))
    response = _csv_response("raspisanie_trenirovok.csv",
        ["№", "Название тренировки", "Тренер", "Специализация", "Дата", "Время", "Длительность, мин", "Количество мест"],
        [[t.id, t.title, t.trainer.full_name, t.trainer.specialization or "", t.training_date.strftime("%d.%m.%Y"),
          t.start_time.strftime("%H:%M"), t.duration_minutes, t.capacity] for t in rows])
    _audit("export", "training", new_values={"exported_rows": len(rows), "filters": request.args.to_dict()})
    return response


@bp.route("/bookings", methods=["GET", "POST"])
def bookings():
    if request.method == "POST":
        try:
            client = db.get_or_404(Client, int(request.form["client_id"]))
            if client.archive_record:
                raise ValueError("Нельзя записать архивного клиента на тренировку.")
            subscription = db.get_or_404(Subscription, int(request.form["subscription_id"]))
            # Lock the training row on databases that support SELECT FOR UPDATE.
            # This serializes capacity checks for concurrent PostgreSQL requests.
            training = Training.query.filter_by(
                id=int(request.form["training_id"])
            ).with_for_update().one_or_none()
            if training is None:
                raise ValueError("Тренировка не найдена.")
            existing = Booking.query.filter_by(client_id=client.id, training_id=training.id).first()
            if existing and existing.status != "cancelled":
                raise ValueError("Клиент уже записан на эту тренировку.")
            occupied = Booking.query.filter_by(training_id=training.id, status="active").count()
            validate_booking(client, subscription, training, occupied)
            if existing:
                existing.subscription_id, existing.status = subscription.id, "active"
                booking = existing
            else:
                booking = Booking(client_id=client.id, subscription_id=subscription.id, training_id=training.id)
                db.session.add(booking)
            db.session.commit()
            visitor_account = Employee.query.filter_by(client_id=client.id, is_active=True).first()
            if visitor_account:
                notify_user(visitor_account.id, "booking_created", "Запись на тренировку подтверждена",
                    f"Вы записаны на «{training.title}» {training.training_date:%d.%m.%Y} в {training.start_time:%H:%M}.")
            trainer_account = Employee.query.filter_by(trainer_id=training.trainer_id, is_active=True).first()
            if trainer_account:
                notify_user(trainer_account.id, "booking_created", "Новая запись на занятие",
                    f"Клиент {client.full_name} записан на «{training.title}».")
            db.session.commit()
            _audit("create_or_reactivate", "booking", booking.id, new_values={"client_id": client.id, "training_id": training.id})
            flash("Клиент записан на тренировку.", "success")
            return redirect(url_for("web.bookings"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            _audit("create", "booking", result="error", new_values={"error": str(error)})
            flash(str(error) if isinstance(error, ValueError) else "Не удалось оформить запись. Обновите страницу и попробуйте ещё раз.", "error")
    return render_template("bookings.html",
        bookings=Booking.query.order_by(Booking.id.desc()).all(),
        clients=Client.query.filter(~Client.archive_record.has()).order_by(Client.full_name).all(),
        subscriptions=Subscription.query.filter_by(status="active").all(),
        trainings=Training.query.order_by(Training.training_date, Training.start_time).all())


@bp.post("/bookings/<int:booking_id>/cancel")
def cancel_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    old_status = booking.status
    if booking.status == "active":
        booking.status = "cancelled"
        db.session.commit()
        visitor_account = Employee.query.filter_by(client_id=booking.client_id, is_active=True).first()
        if visitor_account:
            notify_user(visitor_account.id, "booking_cancelled", "Запись отменена",
                f"Запись на «{booking.training.title}» {booking.training.training_date:%d.%m.%Y} отменена.")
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
            if booking.status == "cancelled":
                raise ValueError("Нельзя отметить посещение отменённой записи.")
            if current_user.role == "trainer" and booking.training.trainer_id != current_user.trainer_id:
                from flask import abort
                abort(403)
            employee = db.session.get(Employee, current_user.id)
            previous_status = booking.attendance.status if booking.attendance else None
            if booking.attendance:
                booking.attendance.status = status
            else:
                db.session.add(Attendance(booking_id=booking.id, status=status, recorded_by=employee.id))
            delta = visit_counter_delta(previous_status, status)
            if delta > 0 and booking.subscription.visit_limit is not None:
                if booking.subscription.visits_used >= booking.subscription.visit_limit:
                    raise ValueError("Лимит посещений абонемента исчерпан.")
            booking.subscription.visits_used = max(0, booking.subscription.visits_used + delta)
            mark_attendance(booking, status)
            db.session.commit()
            _audit("mark_attendance", "booking", booking.id,
                   old_values={"attendance": previous_status}, new_values={"attendance": status})
            flash("Посещение сохранено.", "success")
            return redirect(url_for("web.attendance"))
        except (ValueError, KeyError) as error:
            db.session.rollback()
            _audit("mark_attendance", "booking", result="error", new_values={"error": str(error)})
            flash(str(error) if isinstance(error, ValueError) else "Не удалось сохранить посещение. Обновите страницу и попробуйте ещё раз.", "error")
    booking_query = Booking.query.join(Training)
    if current_user.role == "trainer":
        booking_query = booking_query.filter(Training.trainer_id == current_user.trainer_id) if current_user.trainer_id else booking_query.filter(Booking.id == -1)
    return render_template("attendance.html", bookings=booking_query.order_by(Booking.id.desc()).all())


@bp.get("/export/trainings.xlsx")
def export_trainings_xlsx():
    try:
        query, _sort = training_query(request.args)
        rows = query.all()
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("web.trainings"))
    response = xlsx_response(
        "raspisanie_trenirovok.xlsx", "Тренировки",
        ["№", "Название тренировки", "Тренер", "Специализация", "Дата", "Время", "Длительность, мин", "Количество мест"],
        [[t.id, t.title, t.trainer.full_name, t.trainer.specialization or "",
          t.training_date.strftime("%d.%m.%Y"), t.start_time.strftime("%H:%M"),
          t.duration_minutes, t.capacity] for t in rows],
    )
    _audit("export", "training", new_values={"format": "xlsx", "exported_rows": len(rows), "filters": request.args.to_dict()})
    return response
