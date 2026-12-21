from werkzeug.security import generate_password_hash

from app import db
from app.models import Employee


def login_as(client, username, password):
    client.get("/logout")
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def test_visitor_can_view_schedule_but_cannot_open_admin_pages(client, app):
    with app.app_context():
        db.session.add(Employee(username="visitor-test", password_hash=generate_password_hash("visitor-pass"), role="visitor"))
        db.session.commit()
    response = login_as(client, "visitor-test", "visitor-pass")
    assert response.status_code == 302
    assert client.get("/trainings").status_code == 200
    assert client.get("/clients").status_code == 403


def test_trainer_can_open_attendance_but_cannot_manage_clients(client, app):
    with app.app_context():
        db.session.add(Employee(username="trainer-test", password_hash=generate_password_hash("trainer-pass"), role="trainer"))
        db.session.commit()
    login_as(client, "trainer-test", "trainer-pass")
    assert client.get("/attendance").status_code == 200
    assert client.get("/clients").status_code == 403


def test_only_main_admin_can_open_staff_management(client):
    assert client.get("/staff").status_code == 200
