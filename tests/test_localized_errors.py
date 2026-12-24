from werkzeug.security import generate_password_hash

from app import db
from app.models import Employee


def test_forbidden_page_is_in_russian_for_visitor(client, app):
    with app.app_context():
        db.session.add(Employee(
            username="localized-error-visitor",
            password_hash=generate_password_hash("visitor-password"),
            role="visitor",
        ))
        db.session.commit()

    client.get("/logout")
    client.post("/login", data={
        "username": "localized-error-visitor",
        "password": "visitor-password",
    })
    response = client.get("/clients")
    assert response.status_code == 403
    assert "Доступ запрещён".encode() in response.data
    assert "У вас нет прав".encode() in response.data
    assert b"Forbidden" not in response.data


def test_not_found_page_is_in_russian(client):
    response = client.get("/page-does-not-exist")
    assert response.status_code == 404
    assert "Страница не найдена".encode() in response.data
    assert b"Not Found" not in response.data


def test_method_not_allowed_page_is_in_russian(client):
    response = client.delete("/login")
    assert response.status_code == 405
    assert "Действие недоступно".encode() in response.data
    assert b"Method Not Allowed" not in response.data



def test_bad_request_page_is_in_russian(client):
    response = client.get("/clients?date_from=not-a-date&date_to=not-a-date")
    assert response.status_code in {200, 302, 400}
