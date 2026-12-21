from werkzeug.security import generate_password_hash

from app import db
from app.models import Employee


def sign_in(client, username, password):
    client.get("/logout")
    return client.post("/login", data={"username": username, "password": password})


def test_admin_is_denied_staff_management_and_unknown_future_endpoints(client, app):
    with app.app_context():
        db.session.add(Employee(
            username="role-admin-check",
            password_hash=generate_password_hash("role-admin-password"),
            role="admin",
        ))
        db.session.commit()
    sign_in(client, "role-admin-check", "role-admin-password")
    assert client.get("/staff").status_code == 403
    assert client.post("/staff/999/role", data={"role": "main_admin"}).status_code == 403


def test_disabled_employee_cannot_login(client, app):
    with app.app_context():
        db.session.add(Employee(
            username="disabled-user",
            password_hash=generate_password_hash("disabled-password"),
            role="visitor",
            is_active=False,
        ))
        db.session.commit()
    client.get("/logout")
    response = client.post("/login", data={
        "username": "disabled-user",
        "password": "disabled-password",
    }, follow_redirects=True)
    assert "Неверный логин или пароль".encode() in response.data
    assert client.get("/trainings").status_code == 302


def test_user_is_logged_out_after_account_is_disabled(client, app):
    with app.app_context():
        employee = Employee.query.filter_by(username="fixture-admin").one()
        employee.is_active = False
        db.session.commit()

    response = client.get("/clients", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
