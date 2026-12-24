from datetime import date, time

import pytest
from sqlalchemy.exc import IntegrityError

from app import db
from werkzeug.security import generate_password_hash

from app.models import Booking, Client, Employee, Subscription, Trainer, Training


def test_authenticated_home_page_opens_dashboard_and_login_page_is_available_after_logout(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Обзор".encode("utf-8") in response.data

    client.get("/logout")
    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert "Вход в систему".encode("utf-8") in login_page.data


def test_client_can_be_created_searched_edited_and_deleted(client, app):
    client.post("/settings", data={"action": "creation_lock", "lock_account_creation": ""})
    response = client.post("/clients", data={
        "full_name": "Иван Иванов",
        "phone": "+7 900 123-45-67",
        "email": "ivan@example.com",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Клиент добавлен".encode() in response.data

    with app.app_context():
        record = Client.query.filter_by(phone="+7 900 123-45-67").one()
        client_id = record.id

    response = client.get("/clients?q=Иван")
    assert "Иван Иванов".encode() in response.data

    response = client.post(f"/clients/{client_id}/edit", data={
        "full_name": "Иван Петров",
        "phone": "+7 900 123-45-67",
        "email": "ivan.petrov@example.com",
    }, follow_redirects=True)
    assert "Иван Петров".encode() in response.data

    response = client.post(f"/clients/{client_id}/delete", follow_redirects=True)
    assert "Клиент удалён".encode() in response.data
    assert client.get("/clients").status_code == 200


def test_duplicate_phone_and_invalid_client_data_are_rejected(client, app):
    client.post("/settings", data={"action": "creation_lock", "lock_account_creation": ""})
    payload = {"full_name": "Анна Смирнова", "phone": "1234567890", "email": ""}
    client.post("/clients", data=payload)
    duplicate = client.post("/clients", data={**payload, "full_name": "Мария Иванова"}, follow_redirects=True)
    assert "уже существует".encode() in duplicate.data

    invalid = client.post("/clients", data={"full_name": "A", "phone": "12"}, follow_redirects=True)
    assert "корректный номер".encode() in invalid.data or "от 2 до 150".encode() in invalid.data

    with app.app_context():
        assert Client.query.count() == 1


def test_trainer_can_be_created_searched_edited_and_deleted(client, app):
    response = client.post("/trainers", data={
        "full_name": "Ольга Орлова",
        "specialization": "Йога",
    }, follow_redirects=True)
    assert response.status_code == 200

    with app.app_context():
        trainer_id = Trainer.query.filter_by(full_name="Ольга Орлова").one().id

    assert "Ольга Орлова".encode() in client.get("/trainers?q=Йога").data
    updated = client.post(f"/trainers/{trainer_id}/edit", data={
        "full_name": "Ольга Орлова",
        "specialization": "Пилатес",
    }, follow_redirects=True)
    assert "Пилатес".encode() in updated.data

    deleted = client.post(f"/trainers/{trainer_id}/delete", follow_redirects=True)
    assert "Тренер удалён".encode() in deleted.data


def test_cancelled_booking_can_be_booked_again_without_duplicate(client, app):
    with app.app_context():
        customer = Client(full_name="Тест Клиент", phone="+79990000001")
        coach = Trainer(full_name="Тест Тренер")
        db.session.add_all([customer, coach])
        db.session.flush()
        subscription = Subscription(
            client_id=customer.id, plan_name="10 занятий",
            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
            status="active", visit_limit=10, visits_used=0,
        )
        training = Training(
            trainer_id=coach.id, title="Функциональная",
            training_date=date(2026, 12, 22), start_time=time(10, 0),
            duration_minutes=60, capacity=5,
        )
        db.session.add_all([subscription, training])
        db.session.commit()
        customer_id, subscription_id, training_id = customer.id, subscription.id, training.id

    data = {"client_id": customer_id, "subscription_id": subscription_id, "training_id": training_id}
    client.post("/bookings", data=data)
    with app.app_context():
        booking_id = Booking.query.one().id
    client.post(f"/bookings/{booking_id}/cancel")
    response = client.post("/bookings", data=data, follow_redirects=True)

    assert "Клиент записан".encode() in response.data
    with app.app_context():
        assert Booking.query.count() == 1
        assert Booking.query.one().status == "active"


def test_client_data_survives_application_restart(tmp_path):
    database_uri = f"sqlite:///{tmp_path / 'persistent.db'}"

    class PersistentConfig:
        TESTING = True
        WTF_CSRF_ENABLED = False
        SECRET_KEY = "test-key"
        SQLALCHEMY_DATABASE_URI = database_uri
        SQLALCHEMY_TRACK_MODIFICATIONS = False

    first_app = __import__("app").create_app(PersistentConfig)
    with first_app.app_context():
        db.create_all()
        db.session.add(Client(full_name="Сохранённый клиент", phone="+79990000002"))
        db.session.add(Employee(username="restart-admin", password_hash=generate_password_hash("restart-pass"), role="main_admin"))
        db.session.commit()
        db.session.remove()

    second_app = __import__("app").create_app(PersistentConfig)
    second_client = second_app.test_client()
    second_client.post("/login", data={"username": "restart-admin", "password": "restart-pass"})
    response = second_client.get("/clients")
    assert response.status_code == 200
    assert "Сохранённый клиент".encode() in response.data

    with second_app.app_context():
        db.session.remove()
        db.drop_all()


def test_attendance_updates_subscription_counter_only_once(client, app):
    with app.app_context():
        customer = Client(full_name="Учёт Посещений", phone="+79990000003")
        coach = Trainer(full_name="Тренер Учёта")
        db.session.add_all([customer, coach])
        db.session.flush()
        subscription = Subscription(
            client_id=customer.id, plan_name="5 занятий",
            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
            status="active", visit_limit=5, visits_used=0,
        )
        training = Training(
            trainer_id=coach.id, title="Силовая",
            training_date=date(2026, 12, 22), start_time=time(11, 0),
            duration_minutes=45, capacity=8,
        )
        db.session.add_all([subscription, training])
        db.session.flush()
        booking = Booking(client_id=customer.id, subscription_id=subscription.id, training_id=training.id)
        db.session.add(booking)
        db.session.commit()
        booking_id, subscription_id = booking.id, subscription.id

    client.post("/attendance", data={"booking_id": booking_id, "status": "present"})
    client.post("/attendance", data={"booking_id": booking_id, "status": "present"})
    with app.app_context():
        assert db.session.get(Subscription, subscription_id).visits_used == 1

    client.post("/attendance", data={"booking_id": booking_id, "status": "absent"})
    with app.app_context():
        assert db.session.get(Subscription, subscription_id).visits_used == 0


def test_missing_client_returns_404_and_related_client_cannot_be_deleted(client, app):
    assert client.get("/clients/99999/edit").status_code == 404

    with app.app_context():
        customer = Client(full_name="Связанный Клиент", phone="+79990000004")
        db.session.add(customer)
        db.session.flush()
        subscription = Subscription(
            client_id=customer.id, plan_name="Месячный",
            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
            status="active", visit_limit=None, visits_used=0,
        )
        db.session.add(subscription)
        db.session.commit()
        customer_id = customer.id

    response = client.post(f"/clients/{customer_id}/delete", follow_redirects=True)
    assert "Нельзя удалить клиента".encode() in response.data
    with app.app_context():
        assert db.session.get(Client, customer_id) is not None



def test_overlapping_trainings_for_same_trainer_are_rejected(client, app):
    client.post("/trainers", data={
        "full_name": "Тренер Расписания",
        "specialization": "Функциональный тренинг",
    })
    with app.app_context():
        trainer_id = Trainer.query.filter_by(full_name="Тренер Расписания").one().id

    base_data = {
        "trainer_id": trainer_id,
        "training_date": "2026-12-23",
        "duration_minutes": "60",
        "capacity": "10",
    }
    first = client.post("/trainings", data={
        **base_data, "title": "Первая тренировка", "start_time": "10:00"
    }, follow_redirects=True)
    assert "Тренировка добавлена".encode() in first.data

    overlapping = client.post("/trainings", data={
        **base_data, "title": "Пересекающаяся тренировка", "start_time": "10:30"
    }, follow_redirects=True)
    assert "У тренера уже есть занятие в это время".encode() in overlapping.data

    with app.app_context():
        assert Training.query.filter_by(trainer_id=trainer_id).count() == 1


def test_database_rejects_subscription_with_missing_client(app):
    with app.app_context():
        db.session.add(Subscription(
            client_id=99999,
            plan_name="Некорректный абонемент",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            status="active",
            visit_limit=10,
            visits_used=0,
        ))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        assert Subscription.query.count() == 0


def test_root_redirects_unauthenticated_visitor_to_registration(client):
    client.get("/logout")
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/register")
    registration = client.get("/register")
    assert registration.status_code == 200
    assert "Создать аккаунт".encode("utf-8") in registration.data


def test_public_registration_creates_linked_client_profile(client, app):
    client.get("/logout")
    response = client.post("/register", data={
        "full_name": "Анна Новикова",
        "phone": "+79998887766",
        "email": "anna.novikova@example.test",
        "username": "anna_novikova",
        "password": "secure-pass-123",
        "confirm_password": "secure-pass-123",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Расписание тренировок".encode("utf-8") in response.data
    with app.app_context():
        employee = Employee.query.filter_by(username="anna_novikova").one()
        assert employee.role == "visitor"
        assert employee.client_id is not None
        assert employee.client.full_name == "Анна Новикова"
        assert employee.client.phone == "+79998887766"


def test_visitor_can_book_and_cancel_only_own_training(client, app):
    from datetime import date, time, timedelta
    with app.app_context():
        customer = Client(full_name="Мария Клиент", phone="+79990007771")
        trainer = Trainer(full_name="Игорь Тренер")
        db.session.add_all([customer, trainer])
        db.session.flush()
        visitor = Employee(username="booking-visitor", password_hash=generate_password_hash("visitor-password"), role="visitor", client_id=customer.id)
        subscription = Subscription(client_id=customer.id, plan_name="12 дней", start_date=date.today(), end_date=date.today()+timedelta(days=12), status="active", visit_limit=None, visits_used=0)
        training = Training(trainer_id=trainer.id, title="Йога", training_date=date.today()+timedelta(days=1), start_time=time(10,0), duration_minutes=60, capacity=8)
        db.session.add_all([visitor, subscription, training])
        db.session.commit()
        customer_id, training_id, subscription_id = customer.id, training.id, subscription.id
    client.get("/logout")
    client.post("/login", data={"username":"booking-visitor","password":"visitor-password"})
    booked = client.post("/my-bookings/book", data={"training_id":training_id,"subscription_id":subscription_id}, follow_redirects=True)
    assert "Вы записаны на тренировку".encode("utf-8") in booked.data
    with app.app_context():
        booking = Booking.query.filter_by(client_id=customer_id, training_id=training_id).one()
        booking_id = booking.id
    cancelled = client.post(f"/my-bookings/{booking_id}/cancel", follow_redirects=True)
    assert "Запись отменена".encode("utf-8") in cancelled.data
    with app.app_context():
        assert db.session.get(Booking, booking_id).status == "cancelled"


def test_visitor_membership_page_shows_only_own_subscriptions(client, app):
    from datetime import date, timedelta
    with app.app_context():
        customer = Client(full_name="Пользователь Абонемента", phone="+79990007772")
        db.session.add(customer)
        db.session.flush()
        visitor = Employee(username="membership-visitor", password_hash=generate_password_hash("visitor-password"), role="visitor", client_id=customer.id)
        subscription = Subscription(client_id=customer.id, plan_name="Месяц безлимит", start_date=date.today(), end_date=date.today()+timedelta(days=30), status="active", visit_limit=None, visits_used=4)
        db.session.add_all([visitor, subscription])
        db.session.commit()
    client.get("/logout")
    client.post("/login", data={"username":"membership-visitor","password":"visitor-password"})
    response = client.get("/my-membership")
    assert response.status_code == 200
    assert "Месяц безлимит".encode("utf-8") in response.data
    assert "Без ограничений".encode("utf-8") in response.data


def test_visitor_cannot_book_past_training(client, app):
    from datetime import date, time, timedelta
    with app.app_context():
        customer = Client(full_name="Прошедшая тренировка", phone="+79990007773")
        trainer = Trainer(full_name="Тренер Прошедшей")
        db.session.add_all([customer, trainer])
        db.session.flush()
        visitor = Employee(username="past-visitor", password_hash=generate_password_hash("visitor-password"), role="visitor", client_id=customer.id)
        subscription = Subscription(client_id=customer.id, plan_name="Безлимит", start_date=date.today()-timedelta(days=30), end_date=date.today()+timedelta(days=30), status="active", visit_limit=None, visits_used=0)
        training = Training(trainer_id=trainer.id, title="Прошедшая", training_date=date.today()-timedelta(days=1), start_time=time(10,0), duration_minutes=60, capacity=8)
        db.session.add_all([visitor, subscription, training])
        db.session.commit()
        training_id, subscription_id = training.id, subscription.id
    client.get("/logout")
    client.post("/login", data={"username":"past-visitor","password":"visitor-password"})
    response = client.post("/my-bookings/book", data={"training_id":training_id,"subscription_id":subscription_id}, follow_redirects=True)
    assert "Нельзя записаться на прошедшую тренировку".encode("utf-8") in response.data
    with app.app_context():
        assert Booking.query.filter_by(training_id=training_id).count() == 0


def test_visitor_cannot_cancel_another_clients_booking(client, app):
    from datetime import date, time, timedelta
    with app.app_context():
        own_client = Client(full_name="Свой клиент", phone="+79990007774")
        other_client = Client(full_name="Чужой клиент", phone="+79990007775")
        trainer = Trainer(full_name="Тренер Безопасности")
        db.session.add_all([own_client, other_client, trainer])
        db.session.flush()
        visitor = Employee(username="private-booking-visitor", password_hash=generate_password_hash("visitor-password"), role="visitor", client_id=own_client.id)
        subscription = Subscription(client_id=other_client.id, plan_name="Месяц", start_date=date.today(), end_date=date.today()+timedelta(days=30), status="active", visit_limit=None, visits_used=0)
        training = Training(trainer_id=trainer.id, title="Чужое занятие", training_date=date.today()+timedelta(days=1), start_time=time(12,0), duration_minutes=60, capacity=5)
        db.session.add_all([visitor, subscription, training])
        db.session.flush()
        booking = Booking(client_id=other_client.id, subscription_id=subscription.id, training_id=training.id)
        db.session.add(booking)
        db.session.commit()
        booking_id=booking.id
    client.get("/logout")
    client.post("/login", data={"username":"private-booking-visitor","password":"visitor-password"})
    response=client.post(f"/my-bookings/{booking_id}/cancel")
    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(Booking, booking_id).status == "active"



def test_invalid_login_feedback_does_not_replace_auth_card_position(client):
    client.get("/logout")
    response = client.post("/login", data={"username": "missing-user", "password": "wrong-pass"})
    assert response.status_code == 200
    assert "Неверный логин или пароль.".encode("utf-8") in response.data
    assert b'class="auth-alert-slot"' in response.data
    assert b'role="alert"' in response.data
    assert response.data.index(b'class="auth-alert-slot"') < response.data.index(b'class="auth-card"')


def test_registration_validation_feedback_uses_same_stable_alert_slot(client):
    client.get("/logout")
    response = client.post("/register", data={
        "full_name": "Анна Новикова",
        "phone": "+79990008877",
        "username": "new_visitor",
        "password": "password-123",
        "confirm_password": "different-123",
    })
    assert response.status_code == 200
    assert "Пароли не совпадают.".encode("utf-8") in response.data
    assert b'class="auth-alert-slot"' in response.data
    assert b'class="auth-card"' in response.data
