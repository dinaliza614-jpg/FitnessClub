"""Создание и получение внутренних уведомлений FitnessClub."""
from app import db
from app.models import Employee, Notification


def notify_user(user_id, event_type, title, message):
    if not user_id:
        return None
    notification = Notification(recipient_id=user_id, event_type=event_type, title=title, message=message)
    db.session.add(notification)
    return notification


def notify_role(role, event_type, title, message, exclude_id=None):
    users = Employee.query.filter_by(role=role, is_active=True)
    if exclude_id is not None:
        users = users.filter(Employee.id != exclude_id)
    created = []
    for user in users.all():
        created.append(notify_user(user.id, event_type, title, message))
    return created


def unread_count(user_id):
    return Notification.query.filter_by(recipient_id=user_id, is_read=False).count()
