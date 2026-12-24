from werkzeug.security import generate_password_hash

from app import db
from app.models import Client, Employee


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


def test_main_admin_cannot_disable_or_demote_own_account(client, app):
    client.post("/settings", data={"action": "creation_lock"})
    response = client.post("/staff/1/status", follow_redirects=True)
    assert "Нельзя отключить собственную учётную запись.".encode() in response.data
    response = client.post("/staff/1/role", data={"role": "admin"}, follow_redirects=True)
    assert "Нельзя менять собственную роль.".encode() in response.data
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


def test_root_redirects_trainer_and_visitor_to_allowed_trainings_page(client, app):
    with app.app_context():
        db.session.add_all([
            Employee(username="root-trainer", password_hash=generate_password_hash("trainer-password"), role="trainer"),
            Employee(username="root-visitor", password_hash=generate_password_hash("visitor-password"), role="visitor"),
        ])
        db.session.commit()

    for username, password in [("root-trainer", "trainer-password"), ("root-visitor", "visitor-password")]:
        sign_in(client, username, password)
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/trainings")


def test_root_dashboard_is_available_to_admin(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 200


def test_admin_protection_never_leaves_zero_active_main_admins(client, app):
    client.post("/settings", data={"action": "creation_lock"})
    with app.app_context():
        target = Employee(
            username="second-main-admin",
            password_hash=generate_password_hash("second-admin-password"),
            role="main_admin",
        )
        db.session.add(target)
        db.session.commit()
        target_id = target.id

    # The other main administrator can be blocked while the signed-in one remains active.
    client.post(f"/staff/{target_id}/status", follow_redirects=True)
    with app.app_context():
        assert Employee.query.filter_by(role="main_admin", is_active=True).count() == 1

    # The signed-in last administrator cannot disable or demote themselves.
    response = client.post("/staff/1/status", follow_redirects=True)
    assert "Нельзя отключить собственную учётную запись.".encode() in response.data
    response = client.post("/staff/1/role", data={"role": "admin"}, follow_redirects=True)
    assert "Нельзя менять собственную роль.".encode() in response.data
    with app.app_context():
        remaining = db.session.get(Employee, 1)
        assert remaining.is_active is True
        assert remaining.role == "main_admin"


def test_trainer_cannot_create_training_or_cancel_booking(client, app):
    with app.app_context():
        trainer = Employee(
            username="write-guard-trainer",
            password_hash=generate_password_hash("trainer-password"),
            role="trainer",
        )
        db.session.add(trainer)
        db.session.commit()
    sign_in(client, "write-guard-trainer", "trainer-password")
    assert client.post("/trainings", data={}).status_code == 403
    assert client.post("/bookings/1/cancel").status_code == 403


def test_invalid_login_credentials_are_rejected(client):
    client.get("/logout")
    response = client.post(
        "/login",
        data={"username": "no-such-account", "password": "incorrect-password"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "Неверный логин или пароль.".encode() in response.data
    assert client.get("/trainings", follow_redirects=False).status_code == 302



def test_client_creation_stays_locked_until_main_admin_allows_it(client, app):
    response = client.post("/clients", data={
        "full_name": "Проверка блокировки",
        "phone": "+79990007771",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Создание карточек клиентов заблокировано".encode() in response.data
    with app.app_context():
        assert Client.query.filter_by(phone="+79990007771").count() == 0

    client.post("/settings", data={"action": "creation_lock", "lock_account_creation": ""})
    response = client.post("/clients", data={
        "full_name": "Проверка блокировки",
        "phone": "+79990007771",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Клиент добавлен".encode() in response.data
    with app.app_context():
        assert Client.query.filter_by(phone="+79990007771").count() == 1
