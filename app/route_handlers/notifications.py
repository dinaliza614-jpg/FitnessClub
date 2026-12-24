"""Личный центр уведомлений: пользователь видит только собственные сообщения."""
from datetime import date
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from app import db
from app.models import Booking, Employee, Notification, Subscription, Training
from sqlalchemy.exc import IntegrityError
from app.modules.bookings import validate_booking
from app.modules.notifications import notify_user
from app.routes import bp, _audit


@bp.get("/my-bookings")
def my_bookings():
    if not current_user.client_id:
        return render_template("my_bookings.html", bookings=[], link_missing=True)
    rows = Booking.query.filter_by(client_id=current_user.client_id).order_by(Booking.created_at.desc()).all()
    active_subscriptions = Subscription.query.filter_by(client_id=current_user.client_id, status="active").order_by(Subscription.end_date).all()
    return render_template("my_bookings.html", bookings=rows, link_missing=False, active_subscriptions=active_subscriptions)


@bp.get("/my-membership")
def my_membership():
    if not current_user.client_id:
        return render_template("my_membership.html", subscriptions=[], link_missing=True)
    subscriptions = Subscription.query.filter_by(client_id=current_user.client_id).order_by(
        Subscription.end_date.desc(), Subscription.id.desc()
    ).all()
    return render_template("my_membership.html", subscriptions=subscriptions, link_missing=False)


@bp.get("/notifications")
def notifications():
    items = Notification.query.filter_by(recipient_id=current_user.id).order_by(
        Notification.created_at.desc(), Notification.id.desc()
    ).limit(200).all()
    unread = sum(not item.is_read for item in items)
    return render_template("notifications.html", notifications=items, unread_count=unread)


@bp.post("/notifications/read-all")
def mark_notifications_read():
    Notification.query.filter_by(recipient_id=current_user.id, is_read=False).update(
        {"is_read": True}, synchronize_session=False
    )
    db.session.commit()
    _audit("notifications_read_all", "notification", new_values={"status": "read"})
    flash("Все уведомления отмечены как прочитанные.", "success")
    return redirect(url_for("web.notifications"))


@bp.post("/my-bookings/book")
def create_my_booking():
    if not current_user.client_id:
        flash("Профиль клиента не привязан к учётной записи. Обратитесь к администратору клуба.", "error")
        return redirect(url_for("web.trainings"))
    try:
        training_id = int(request.form.get("training_id", ""))
        subscription_id = int(request.form.get("subscription_id", ""))
        training = Training.query.filter_by(id=training_id).with_for_update().one_or_none()
        subscription = Subscription.query.filter_by(
            id=subscription_id, client_id=current_user.client_id
        ).one_or_none()
        if training is None:
            raise ValueError("Тренировка не найдена.")
        if training.training_date < date.today():
            raise ValueError("Нельзя записаться на прошедшую тренировку.")
        if subscription is None:
            raise ValueError("Выберите свой действующий абонемент.")
        existing = Booking.query.filter_by(
            client_id=current_user.client_id, training_id=training.id
        ).first()
        if existing and existing.status != "cancelled":
            raise ValueError("Вы уже записаны на эту тренировку.")
        occupied = Booking.query.filter_by(training_id=training.id, status="active").count()
        validate_booking(current_user.client, subscription, training, occupied)
        if existing:
            existing.subscription_id = subscription.id
            existing.status = "active"
            booking = existing
        else:
            booking = Booking(
                client_id=current_user.client_id,
                subscription_id=subscription.id,
                training_id=training.id,
            )
            db.session.add(booking)
        db.session.commit()
        notify_user(current_user.id, "booking_created", "Запись подтверждена",
                    f"Вы записаны на «{training.title}» {training.training_date:%d.%m.%Y} в {training.start_time:%H:%M}.")
        trainer_account = Employee.query.filter_by(trainer_id=training.trainer_id, is_active=True).first()
        if trainer_account:
            notify_user(trainer_account.id, "booking_created", "Новая запись на занятие",
                        f"Клиент {current_user.client.full_name} записан на «{training.title}».")
        db.session.commit()
        _audit("visitor_booking_create", "booking", booking.id, new_values={
            "client_id": current_user.client_id, "training_id": training.id,
            "subscription_id": subscription.id,
        })
        flash("Вы записаны на тренировку. Она появилась в разделе «Мои записи».", "success")
    except (ValueError, TypeError, IntegrityError) as error:
        db.session.rollback()
        flash("Вы уже записаны на это занятие или данные записи изменились." if isinstance(error, IntegrityError) else (str(error) if isinstance(error, ValueError) else "Не удалось создать запись. Обновите расписание и попробуйте ещё раз."), "error")
    return redirect(url_for("web.trainings"))


@bp.post("/my-bookings/<int:booking_id>/cancel")
def cancel_my_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if not current_user.client_id or booking.client_id != current_user.client_id:
        abort(403)
    if booking.status != "active":
        flash("Эту запись уже нельзя отменить.", "error")
        return redirect(url_for("web.my_bookings"))
    booking.status = "cancelled"
    db.session.commit()
    trainer_account = Employee.query.filter_by(
        trainer_id=booking.training.trainer_id, is_active=True
    ).first()
    if trainer_account:
        notify_user(trainer_account.id, "booking_cancelled", "Запись отменена",
                    f"Клиент {booking.client.full_name} отменил запись на «{booking.training.title}».")
    db.session.commit()
    _audit("visitor_booking_cancel", "booking", booking.id,
           old_values={"status": "active"}, new_values={"status": "cancelled"})
    flash("Запись отменена.", "success")
    return redirect(url_for("web.my_bookings"))
