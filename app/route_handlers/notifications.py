"""Личный центр уведомлений: пользователь видит только собственные сообщения."""
from flask import flash, redirect, render_template, url_for
from flask_login import current_user
from app import db
from app.models import Notification
from app.routes import bp, _audit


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
