from werkzeug.security import generate_password_hash

from app import db
from app.models import Client, Employee


def test_visitor_can_login_by_username_or_linked_email(client, app):
    with app.app_context():
        customer = Client(
            full_name="Тестовый Клиент",
            phone="+79990001122",
            email="client.login@example.test",
        )
        db.session.add(customer)
        db.session.flush()
        employee = Employee(
            username="client_tag",
            password_hash=generate_password_hash("client-pass-123"),
            role="visitor",
            client_id=customer.id,
        )
        db.session.add(employee)
        db.session.commit()

    client.get("/logout")
    by_username = client.post(
        "/login",
        data={"username": "client_tag", "password": "client-pass-123"},
        follow_redirects=False,
    )
    assert by_username.status_code == 302
    assert by_username.headers["Location"].endswith("/trainings")

    client.get("/logout")
    by_email = client.post(
        "/login",
        data={"username": "CLIENT.LOGIN@EXAMPLE.TEST", "password": "client-pass-123"},
        follow_redirects=False,
    )
    assert by_email.status_code == 302
    assert by_email.headers["Location"].endswith("/trainings")


def test_login_by_email_rejects_wrong_password_and_does_not_authenticate(client, app):
    with app.app_context():
        customer = Client(
            full_name="Другой Клиент",
            phone="+79990001123",
            email="another.login@example.test",
        )
        db.session.add(customer)
        db.session.flush()
        db.session.add(Employee(
            username="another_tag",
            password_hash=generate_password_hash("correct-pass-123"),
            role="visitor",
            client_id=customer.id,
        ))
        db.session.commit()

    client.get("/logout")
    response = client.post(
        "/login",
        data={"username": "another.login@example.test", "password": "incorrect-pass"},
    )
    assert response.status_code == 200
    assert "Неверный логин или пароль.".encode("utf-8") in response.data
    assert client.get("/my-bookings").status_code in {302, 401}
