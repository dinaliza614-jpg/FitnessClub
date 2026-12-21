"""Business operations and validation for client records."""
import re

from sqlalchemy import or_

from app import db
from app.models import Client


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


def search_clients(query=""):
    statement = Client.query
    query = (query or "").strip()
    if query:
        pattern = f"%{query}%"
        statement = statement.filter(
            or_(Client.full_name.ilike(pattern), Client.phone.ilike(pattern), Client.email.ilike(pattern))
        )
    return statement.order_by(Client.full_name).all()


def create_client(full_name, phone, email=None):
    full_name, phone, email = validate_client_data(full_name, phone, email)
    if Client.query.filter_by(phone=phone).first():
        raise ValueError("Клиент с таким телефоном уже существует.")
    if email and Client.query.filter_by(email=email).first():
        raise ValueError("Клиент с таким e-mail уже существует.")
    client = Client(full_name=full_name, phone=phone, email=email)
    db.session.add(client)
    db.session.commit()
    return client


def update_client(client, full_name, phone, email=None):
    full_name, phone, email = validate_client_data(full_name, phone, email)
    if Client.query.filter(Client.phone == phone, Client.id != client.id).first():
        raise ValueError("Клиент с таким телефоном уже существует.")
    if email and Client.query.filter(Client.email == email, Client.id != client.id).first():
        raise ValueError("Клиент с таким e-mail уже существует.")
    client.full_name = full_name
    client.phone = phone
    client.email = email
    db.session.commit()
    return client
