from datetime import date, time, timedelta
from werkzeug.security import generate_password_hash
from app import db
from app.models import ActionLog, Attendance, Booking, Client, ClientArchive, Employee, Subscription, Trainer, Training


def make_client_with_admin_context():
    customer = Client(full_name="Архивный Клиент", phone="+79991112233", email="archive@example.test")
    trainer = Trainer(full_name="Тренер Архива")
    db.session.add_all([customer, trainer])
    db.session.flush()
    return customer, trainer


def test_client_archive_hides_from_main_list_and_keeps_record(client, app):
    with app.app_context():
        customer, _ = make_client_with_admin_context()
        db.session.commit()
        client_id = customer.id
    response = client.post(f"/clients/{client_id}/archive", follow_redirects=True)
    assert response.status_code == 200
    assert "перемещён в архив".encode() in response.data
    assert "Архивный Клиент".encode() not in client.get("/clients").data
    assert "Архивный Клиент".encode() in client.get("/clients/archive").data
    with app.app_context():
        record = ClientArchive.query.filter_by(client_id=client_id).one()
        assert record.archived_at is not None
        assert record.archived_by == "fixture-admin"
        assert db.session.get(Client, client_id) is not None


def test_client_can_be_restored_from_archive(client, app):
    with app.app_context():
        customer, _ = make_client_with_admin_context()
        db.session.add(ClientArchive(client=customer, archived_by="fixture-admin"))
        db.session.commit()
        client_id = customer.id
    response = client.post(f"/clients/{client_id}/restore", follow_redirects=True)
    assert response.status_code == 200
    assert "восстановлен из архива".encode() in response.data
    with app.app_context():
        assert ClientArchive.query.filter_by(client_id=client_id).count() == 0
    assert "Архивный Клиент".encode() in client.get("/clients").data


def test_archive_rejected_for_current_active_membership(client, app):
    with app.app_context():
        customer, _ = make_client_with_admin_context()
        db.session.add(Subscription(client=customer, plan_name="Месяц", start_date=date.today()-timedelta(days=1),
            end_date=date.today()+timedelta(days=10), status="active", visit_limit=None, visits_used=0))
        db.session.commit()
        client_id = customer.id
    response = client.post(f"/clients/{client_id}/archive", follow_redirects=True)
    assert "действующим абонементом".encode() in response.data
    with app.app_context():
        assert ClientArchive.query.filter_by(client_id=client_id).count() == 0


def test_archive_rejected_for_future_active_booking(client, app):
    with app.app_context():
        customer, trainer = make_client_with_admin_context()
        subscription = Subscription(client=customer, plan_name="10 занятий", start_date=date.today(),
            end_date=date.today()+timedelta(days=30), status="cancelled", visit_limit=10, visits_used=0)
        training = Training(trainer=trainer, title="Будущая", training_date=date.today()+timedelta(days=1),
            start_time=time(10), duration_minutes=60, capacity=5)
        db.session.add_all([subscription, training])
        db.session.flush()
        db.session.add(Booking(client=customer, subscription=subscription, training=training, status="active"))
        db.session.commit()
        client_id = customer.id
    response = client.post(f"/clients/{client_id}/archive", follow_redirects=True)
    assert "будущими записями".encode() in response.data
    with app.app_context():
        assert ClientArchive.query.filter_by(client_id=client_id).count() == 0


def test_repeated_archive_is_rejected(client, app):
    with app.app_context():
        customer, _ = make_client_with_admin_context()
        db.session.add(ClientArchive(client=customer, archived_by="fixture-admin"))
        db.session.commit()
        client_id = customer.id
    response = client.post(f"/clients/{client_id}/archive", follow_redirects=True)
    assert "уже находится в архиве".encode() in response.data
    with app.app_context():
        assert ClientArchive.query.filter_by(client_id=client_id).count() == 1


def test_archived_client_cannot_receive_new_subscription(client, app):
    with app.app_context():
        customer, _ = make_client_with_admin_context()
        db.session.add(ClientArchive(client=customer, archived_by="fixture-admin"))
        db.session.commit()
        client_id = customer.id
    response = client.post("/subscriptions", data={"client_id": client_id, "plan_name": "Новый",
        "start_date": date.today().isoformat(), "end_date": (date.today()+timedelta(days=30)).isoformat(),
        "visit_limit": ""}, follow_redirects=True)
    assert "архивному клиенту".encode() in response.data
    with app.app_context():
        assert Subscription.query.filter_by(client_id=client_id).count() == 0


def test_archive_state_survives_new_app_instance(tmp_path):
    from app import create_app
    database_uri = f"sqlite:///{tmp_path / 'archive-persistent.db'}"
    class PersistentConfig:
        TESTING = True
        SECRET_KEY = "test-key"
        SQLALCHEMY_DATABASE_URI = database_uri
        SQLALCHEMY_TRACK_MODIFICATIONS = False
    first = create_app(PersistentConfig)
    with first.app_context():
        db.create_all()
        customer = Client(full_name="Переживший перезапуск", phone="+79991112234")
        db.session.add(customer)
        db.session.flush()
        db.session.add(ClientArchive(client=customer, archived_by="fixture-admin"))
        db.session.commit()
        db.session.remove()
    second = create_app(PersistentConfig)
    with second.app_context():
        stored = Client.query.filter_by(phone="+79991112234").one()
        assert stored.archive_record is not None
        assert stored.archive_record.archived_at is not None
        db.session.remove()
        db.drop_all()


def test_visitor_role_cannot_open_or_change_archive(client, app):
    with app.app_context():
        visitor = Employee(username="archive-visitor", password_hash=generate_password_hash("visitor-pass"), role="visitor")
        db.session.add(visitor)
        db.session.commit()
    client.get("/logout")
    client.post("/login", data={"username":"archive-visitor","password":"visitor-pass"})
    assert client.get("/clients/archive").status_code == 403
    assert client.post("/clients/1/archive").status_code == 403


def test_archiving_preserves_subscription_booking_and_attendance_history(client, app):
    with app.app_context():
        customer, trainer = make_client_with_admin_context()
        expired = Subscription(client=customer, plan_name="Завершённый абонемент",
            start_date=date.today()-timedelta(days=40), end_date=date.today()-timedelta(days=10),
            status="expired", visit_limit=10, visits_used=1)
        old_training = Training(trainer=trainer, title="Прошедшая тренировка",
            training_date=date.today()-timedelta(days=2), start_time=time(10),
            duration_minutes=60, capacity=5)
        db.session.add_all([expired, old_training])
        db.session.flush()
        old_booking = Booking(client=customer, subscription=expired, training=old_training, status="cancelled")
        db.session.add(old_booking)
        db.session.flush()
        db.session.add(Attendance(booking=old_booking, status="present", recorded_by=1))
        db.session.commit()
        client_id, subscription_id, booking_id = customer.id, expired.id, old_booking.id
    response = client.post(f"/clients/{client_id}/archive", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Client, client_id).archive_record is not None
        assert db.session.get(Subscription, subscription_id) is not None
        assert db.session.get(Booking, booking_id) is not None
        assert Attendance.query.filter_by(booking_id=booking_id).one().status == "present"
        log = ActionLog.query.filter_by(action="archive", entity_type="client", entity_id=client_id).one()
        assert log.result == "success"
        assert log.actor == "fixture-admin"
