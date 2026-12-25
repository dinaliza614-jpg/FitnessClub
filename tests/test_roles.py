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



def test_admin_can_create_trainer_with_login_account(client, app):
    with app.app_context():
        db.session.add(Employee(username="trainer-creator-admin", password_hash=generate_password_hash("admin-pass-123"), role="admin"))
        db.session.commit()
    login_as(client, "trainer-creator-admin", "admin-pass-123")
    response = client.post("/trainers", data={
        "full_name": "Тренер от администратора",
        "specialization": "Пилатес",
        "username": "trainer-new-login",
        "email": "trainer-new@example.test",
        "password": "TrainerPass123",
    }, follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/trainers")
    with app.app_context():
        from app.models import Trainer
        trainer = Trainer.query.filter_by(full_name="Тренер от администратора").one()
        assert trainer.specialization == "Пилатес"
        account = Employee.query.filter_by(username="trainer-new-login").one()
        assert account.role == "trainer"
        assert account.trainer_id == trainer.id
        assert account.email == "trainer-new@example.test"


def test_only_main_admin_can_open_staff_management(client):
    assert client.get("/staff").status_code == 200


def test_public_registration_creates_visitor_and_logs_user_outside_staff_area(client, app):
    client.get("/logout")
    response = client.post(
        "/register",
        data={
            "full_name": "Новый Посетитель",
            "phone": "+79990001122",
            "email": "new-visitor@example.test",
            "username": "new-visitor",
            "password": "visitor-secret1",
            "confirm_password": "visitor-secret1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/trainings")
    assert client.get("/trainings").status_code == 200
    assert client.get("/clients").status_code == 403
    with app.app_context():
        employee = Employee.query.filter_by(username="new-visitor").one()
        assert employee.role == "visitor"
        assert employee.client_id is not None
        assert employee.client.full_name == "Новый Посетитель"


def test_registration_rejects_short_password_and_duplicate_username(client, app):
    client.get("/logout")
    short_password = client.post(
        "/register",
        data={"full_name": "Короткий Пароль", "phone": "+79990001123", "username": "short-user", "password": "123", "confirm_password": "123"},
    )
    assert "не менее 8".encode() in short_password.data
    duplicate = client.post(
        "/register",
        data={"full_name": "Дубликат Логина", "phone": "+79990001124", "username": "fixture-admin", "password": "valid-pass-123", "confirm_password": "valid-pass-123"},
    )
    assert "уже существует".encode() in duplicate.data


def test_admin_cannot_manage_staff_and_visitor_cannot_post_schedule(client, app):
    with app.app_context():
        db.session.add_all([
            Employee(username="ordinary-admin", password_hash=generate_password_hash("admin-pass-123"), role="admin"),
            Employee(username="ordinary-visitor", password_hash=generate_password_hash("visitor-pass-123"), role="visitor"),
        ])
        db.session.commit()
    login_as(client, "ordinary-admin", "admin-pass-123")
    assert client.get("/staff").status_code == 403
    login_as(client, "ordinary-visitor", "visitor-pass-123")
    assert client.get("/trainings").status_code == 200
    assert client.post("/trainings", data={}).status_code == 403



def test_registration_password_requires_latin_letter_and_digit(client):
    client.get("/logout")
    invalid_passwords = ["12345678", "abcdefgh", "абвгдежз1", "пароль123"]
    for index, password in enumerate(invalid_passwords):
        response = client.post(
            "/register",
            data={
                "full_name": f"Тестовый Клиент {index}",
                "phone": f"+7999000200{index}",
                "username": f"password-rule-{index}",
                "password": password,
                "confirm_password": password,
            },
        )
        assert "латинскую букву".encode() in response.data
    valid = client.post(
        "/register",
        data={
            "full_name": "Корректный Клиент",
            "phone": "+79990002099",
            "username": "password-rule-valid",
            "password": "Fitness123",
            "confirm_password": "Fitness123",
        },
        follow_redirects=False,
    )
    assert valid.status_code == 302
    assert valid.headers["Location"].endswith("/trainings")



def test_trainer_can_log_in_without_email(client, app):
    with app.app_context():
        from app.models import Trainer
        trainer = Trainer(full_name="Тренер Без Почты", specialization="Йога")
        db.session.add(trainer)
        db.session.flush()
        db.session.add(Employee(username="trainer-no-email", password_hash=generate_password_hash("TrainerPass123"), role="trainer", trainer_id=trainer.id))
        db.session.commit()
    client.get("/logout")
    response = client.post("/login", data={"username": "trainer-no-email", "password": "TrainerPass123"})
    assert response.status_code == 302
    assert client.get("/attendance").status_code == 200



def test_trainer_can_select_clients_and_schedule_individual_meetings(client, app):
    from datetime import date
    from app.models import Client, IndividualSession, Trainer
    with app.app_context():
        trainer = Trainer(full_name="Тренер Индивидуальный", specialization="Персональные занятия")
        client_record = Client(full_name="Клиент Для Встречи", phone="+79990009991")
        db.session.add_all([trainer, client_record])
        db.session.flush()
        trainer_account = Employee.query.filter_by(username="trainer-test").first()
        if trainer_account is None:
            trainer_account = Employee(username="trainer-test", password_hash=generate_password_hash("trainer-pass"), role="trainer")
            db.session.add(trainer_account)
        trainer_account.trainer_id = trainer.id
        db.session.commit()
        client_id, trainer_id = client_record.id, trainer.id
    login_as(client, "trainer-test", "trainer-pass")
    assert client.get("/trainer/clients").status_code == 200
    response = client.post("/trainer/sessions", data={
        "client_id": str(client_id),
        "session_date": date.today().isoformat(),
        "start_time": "15:00",
        "duration_minutes": "60",
        "note": "Первичная консультация",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        appointment = IndividualSession.query.one()
        assert appointment.client_id == client_id
        assert appointment.trainer_id == trainer_id
    assert client.get("/clients").status_code == 403
