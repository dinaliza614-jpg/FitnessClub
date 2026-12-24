from datetime import date, time, timedelta

from werkzeug.security import generate_password_hash

from app import db
from app.models import Booking, Client, Employee, Subscription, Trainer, Training


DEMO_PASSWORD = "Demo12345"
DEMO_ACCOUNTS = [
    ("demo_main_admin", "main_admin"),
    ("demo_admin", "admin"),
    ("demo_trainer", "trainer"),
    ("demo_visitor", "visitor"),
]


def test_demo_credentials_authenticate_and_roles_reach_expected_pages(client, app):
    with app.app_context():
        trainer_profile = Trainer(full_name="Тестовый тренер", specialization="Йога")
        client_profile = Client(full_name="Тестовый посетитель", phone="+79990009991")
        db.session.add_all([trainer_profile, client_profile])
        db.session.flush()

        subscription = Subscription(
            client_id=client_profile.id,
            plan_name="Проверочный абонемент",
            start_date=date.today() - timedelta(days=1),
            end_date=date.today() + timedelta(days=30),
            status="active",
            visit_limit=10,
            visits_used=0,
        )
        training = Training(
            trainer_id=trainer_profile.id,
            title="Проверочная тренировка",
            training_date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            duration_minutes=60,
            capacity=10,
        )
        db.session.add_all([subscription, training])
        db.session.flush()

        demo_users = {}
        for username, role in DEMO_ACCOUNTS:
            user = Employee(
                username=username,
                password_hash=generate_password_hash(DEMO_PASSWORD),
                role=role,
                is_active=True,
            )
            if role == "trainer":
                user.trainer_id = trainer_profile.id
            elif role == "visitor":
                user.client_id = client_profile.id
            db.session.add(user)
            demo_users[role] = user

        db.session.flush()
        db.session.add(Booking(
            client_id=client_profile.id,
            subscription_id=subscription.id,
            training_id=training.id,
            status="active",
        ))
        db.session.commit()

    for username, role in DEMO_ACCOUNTS:
        client.get("/logout")
        response = client.post(
            "/login",
            data={"username": username, "password": DEMO_PASSWORD},
            follow_redirects=False,
        )
        assert response.status_code == 302, username

        assert client.get("/profile").status_code == 200, username
        settings_page = client.get("/settings")
        assert settings_page.status_code == 200, username
        if role != "main_admin":
            assert client.post("/clients", data={"full_name": "Недоступный клиент", "phone": "+79990007772"}).status_code == 403, username
            assert "Блокировать создание пользователей" not in settings_page.get_data(as_text=True), username
            denied = client.post("/settings", data={"action": "creation_lock", "lock_account_creation": "on"})
            assert denied.status_code == 403, username
        assert client.get("/notifications").status_code == 200, username

        if role == "main_admin":
            assert client.get("/").status_code == 200, username
            assert client.get("/clients").status_code == 200, username
            assert client.get("/trainers").status_code == 200, username
            assert client.get("/subscriptions").status_code == 200, username
            assert client.get("/bookings").status_code == 200, username
            assert client.get("/attendance").status_code == 200, username
            assert client.get("/staff").status_code == 200, username
            assert client.get("/logs").status_code == 200, username
            assert client.get("/data-tools").status_code == 200, username
        elif role == "admin":
            assert client.get("/").status_code == 200, username
            assert client.get("/clients").status_code == 200, username
            assert client.get("/trainers").status_code == 200, username
            assert client.get("/subscriptions").status_code == 200, username
            assert client.get("/bookings").status_code == 200, username
            assert client.get("/attendance").status_code == 200, username
            assert client.get("/staff").status_code == 403, username
            assert client.get("/logs").status_code == 200, username
            assert client.get("/data-tools").status_code == 200, username
        elif role == "trainer":
            schedule = client.get("/trainings")
            attendance = client.get("/attendance")
            assert schedule.status_code == 200, username
            assert attendance.status_code == 200, username
            assert "Проверочная тренировка".encode() in schedule.data, username
            assert "(Активна)".encode() in attendance.data, username
            assert "(active)".encode() not in attendance.data, username
            assert client.get("/clients").status_code == 403, username
            assert client.get("/staff").status_code == 403, username
        else:
            schedule = client.get("/trainings")
            bookings = client.get("/my-bookings")
            membership = client.get("/my-membership")
            assert schedule.status_code == 200, username
            assert bookings.status_code == 200, username
            assert membership.status_code == 200, username
            assert "Активна".encode() in bookings.data, username
            assert "Действует".encode() in membership.data, username
            assert ">active<".encode() not in bookings.data, username
            assert client.get("/attendance").status_code == 403, username
            assert client.get("/clients").status_code == 403, username
            assert client.get("/staff").status_code == 403, username
