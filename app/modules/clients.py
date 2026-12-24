"""Business operations and validation for client records."""
import re
from datetime import date, datetime

from sqlalchemy import or_

from app import db
from app.models import Booking, Client, ClientArchive, Employee, Subscription, Training


def validate_client_data(full_name, phone, email=None):
    full_name = (full_name or "").strip()
    phone = (phone or "").strip()
    email = (email or "").strip() or None

    if len(full_name) < 2 or len(full_name) > 150:
        raise ValueError("ФИО должно содержать от 2 до 150 символов.")
    digits = re.sub(r"\D", "", phone)
    if not re.fullmatch(r"[+\d\s()\-]{7,20}", phone) or not 7 <= len(digits) <= 15:
        raise ValueError("Введите корректный номер телефона (от 7 до 15 цифр).")
    if email and (len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
        raise ValueError("Введите корректный адрес электронной почты.")
    return full_name, phone, email


CLIENT_SORTS = {
    "name_asc": Client.full_name.asc(),
    "name_desc": Client.full_name.desc(),
    "phone_asc": Client.phone.asc(),
    "phone_desc": Client.phone.desc(),
}


def client_query(args):
    """Build a database query using all supplied client search filters."""
    statement = Client.query.join(Employee, Employee.client_id == Client.id).filter(Employee.role == "visitor")
    state = (args.get("state") or "active").strip()
    if state == "archived":
        statement = statement.filter(Client.archive_record.has())
    else:
        statement = statement.filter(~Client.archive_record.has())
    query = (args.get("q") or "").strip()
    if query:
        pattern = f"%{query}%"
        statement = statement.filter(
            or_(Client.full_name.ilike(pattern), Client.phone.ilike(pattern), Client.email.ilike(pattern))
        )

    email_filter = (args.get("email") or "").strip()
    if email_filter == "with":
        statement = statement.filter(Client.email.isnot(None), Client.email != "")
    elif email_filter == "without":
        statement = statement.filter(or_(Client.email.is_(None), Client.email == ""))

    subscription_status = (args.get("subscription_status") or "").strip()
    if subscription_status in {"active", "frozen", "expired", "cancelled"}:
        statement = statement.filter(Client.subscriptions.any(Subscription.status == subscription_status))

    booking_filter = (args.get("has_bookings") or "").strip()
    if booking_filter == "yes":
        statement = statement.filter(Client.bookings.any(Booking.status != "cancelled"))
    elif booking_filter == "no":
        statement = statement.filter(~Client.bookings.any(Booking.status != "cancelled"))

    sort = args.get("sort", "name_asc")
    if sort not in CLIENT_SORTS:
        sort = "name_asc"
    return statement.order_by(CLIENT_SORTS[sort], Client.id.asc()), sort


def search_clients(query=""):
    """Backward-compatible helper used by existing callers and tests."""
    statement, _sort = client_query({"q": query})
    return statement.all()


def create_client(full_name, phone, email=None):
    full_name, phone, email = validate_client_data(full_name, phone, email)
    if Client.query.filter_by(phone=phone).first():
        raise ValueError("Клиент с таким телефоном уже существует.")
    if email and Client.query.filter_by(email=email).first():
        raise ValueError("Клиент с таким адресом электронной почты уже существует.")
    client = Client(full_name=full_name, phone=phone, email=email)
    db.session.add(client)
    db.session.commit()
    return client


def update_client(client, full_name, phone, email=None):
    full_name, phone, email = validate_client_data(full_name, phone, email)
    if Client.query.filter(Client.phone == phone, Client.id != client.id).first():
        raise ValueError("Клиент с таким телефоном уже существует.")
    if email and Client.query.filter(Client.email == email, Client.id != client.id).first():
        raise ValueError("Клиент с таким адресом электронной почты уже существует.")
    client.full_name = full_name
    client.phone = phone
    client.email = email
    db.session.commit()
    return client


def archive_client(client, actor):
    """Archive a client only when no current membership or future active booking remains."""
    if client.archive_record:
        raise ValueError("Клиент уже находится в архиве.")
    today = date.today()
    active_membership = Subscription.query.filter(
        Subscription.client_id == client.id,
        Subscription.status == "active",
        Subscription.end_date >= today,
    ).first()
    if active_membership:
        raise ValueError("Нельзя архивировать клиента с действующим абонементом. Сначала завершите или отмените абонемент.")
    future_booking = Booking.query.join(Training).filter(
        Booking.client_id == client.id,
        Booking.status == "active",
        Training.training_date >= today,
    ).first()
    if future_booking:
        raise ValueError("Нельзя архивировать клиента с активными будущими записями. Сначала отмените записи.")
    record = ClientArchive(client_id=client.id, archived_at=datetime.utcnow(), archived_by=actor)
    db.session.add(record)
    db.session.flush()
    return record


def restore_client(client):
    """Remove archive marker after checking that the client can be used again."""
    if not client.archive_record:
        raise ValueError("Клиент не находится в архиве.")
    duplicate_phone = Client.query.filter(
        Client.id != client.id, Client.phone == client.phone
    ).first()
    duplicate_email = Client.query.filter(
        Client.id != client.id, Client.email == client.email, Client.email.isnot(None)
    ).first() if client.email else None
    if duplicate_phone or duplicate_email:
        raise ValueError("Невозможно восстановить клиента: контактные данные уже используются другой карточкой.")
    db.session.delete(client.archive_record)
    db.session.flush()
    return client
