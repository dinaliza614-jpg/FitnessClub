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



def test_main_admin_can_disable_and_reenable_another_account(client, app):
    with app.app_context():
        employee = Employee(
            username="managed-visitor",
            password_hash=generate_password_hash("visitor-password"),
            role="visitor",
        )
        db.session.add(employee)
        db.session.commit()
        employee_id = employee.id

    response = client.post(f"/staff/{employee_id}/status", follow_redirects=False)
    assert response.status_code == 302
    with app.app_context():
        employee = db.session.get(Employee, employee_id)
        assert employee.is_active is False

    client.post(f"/staff/{employee_id}/status", follow_redirects=False)
    with app.app_context():
        employee = db.session.get(Employee, employee_id)
        assert employee.is_active is True


def test_last_active_main_admin_cannot_be_disabled_or_demoted(client, app):
    response = client.post("/staff/1/status", follow_redirects=True)
    assert "последнего активного главного администратора".encode() in response.data
    response = client.post("/staff/1/role", data={"role": "admin"}, follow_redirects=True)
    assert "последнего активного главного администратора".encode() in response.data
    with app.app_context():
        employee = Employee.query.filter_by(username="fixture-admin").one()
        assert employee.is_active is True
        assert employee.role == "main_admin"


def test_admin_cannot_change_account_status(client, app):
    with app.app_context():
        db.session.add(Employee(
            username="role-admin-status",
            password_hash=generate_password_hash("role-admin-password"),
            role="admin",
        ))
        db.session.commit()
    sign_in(client, "role-admin-status", "role-admin-password")
    assert client.post("/staff/1/status").status_code == 403
