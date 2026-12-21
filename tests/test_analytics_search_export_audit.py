from datetime import date, time, timedelta

from app import db
from app.models import ActionLog, Attendance, Booking, Client, Employee, Subscription, Trainer, Training


def _make_schedule():
    trainer = Trainer(full_name="Анна Тестова", specialization="Йога")
    client = Client(full_name="Иван Тестовый", phone="+79991112233", email="ivan@example.test")
    employee = Employee(username="test-admin", password_hash="test-hash")
    db.session.add_all([trainer, client, employee])
    db.session.flush()
    subscription = Subscription(client_id=client.id, plan_name="Тестовый",
        start_date=date.today() - timedelta(days=2), end_date=date.today() + timedelta(days=20),
        status="active", visit_limit=10, visits_used=1)
    db.session.add(subscription)
    db.session.flush()
    first = Training(trainer_id=trainer.id, title="Йога для начинающих",
        training_date=date.today(), start_time=time(10, 0), duration_minutes=60, capacity=12)
    second = Training(trainer_id=trainer.id, title="Йога продвинутая",
        training_date=date.today() + timedelta(days=1), start_time=time(11, 0), duration_minutes=60, capacity=8)
    db.session.add_all([first, second])
    db.session.flush()
    booking = Booking(client_id=client.id, subscription_id=subscription.id, training_id=first.id, status="attended")
    db.session.add(booking)
    db.session.flush()
    db.session.add(Attendance(booking_id=booking.id, status="present", recorded_by=employee.id))
    db.session.commit()
    return trainer, client, subscription, first, second, booking


def test_training_search_combines_filters_and_sorting(client, app):
    with app.app_context():
        trainer, _client, _subscription, first, second, _booking = _make_schedule()
        trainer_id = trainer.id
        first_id, second_id = first.id, second.id
    response = client.get(
        f"/trainings?q=йога&trainer_id={trainer_id}&date_from={date.today().isoformat()}"
        f"&date_to={(date.today() + timedelta(days=1)).isoformat()}&capacity_min=8&sort=date_desc"
    )
    assert response.status_code == 200
    advanced = "Йога продвинутая".encode("utf-8")
    beginner = "Йога для начинающих".encode("utf-8")
    assert advanced in response.data
    assert response.data.find(advanced) < response.data.find(beginner)
    assert "Найдено: 2".encode("utf-8") in response.data


def test_training_filter_empty_result_and_reset(client):
    response = client.get("/trainings?q=nonexistent-training")
    assert response.status_code == 200
    assert "Ничего не найдено".encode() in response.data
    assert "Сбросить фильтры".encode() in response.data


def test_filtered_csv_export_contains_russian_data(client, app):
    with app.app_context():
        _make_schedule()
    response = client.get("/export/trainings.csv?q=Йога")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    decoded = response.data.decode("utf-8-sig")
    assert "Название тренировки" in decoded
    assert "Йога для начинающих" in decoded


def test_analytics_calculates_metrics_from_database(client, app):
    with app.app_context():
        _make_schedule()
    response = client.get(f"/analytics?date_from={date.today().isoformat()}&date_to={(date.today() + timedelta(days=1)).isoformat()}")
    assert response.status_code == 200
    assert "Тренировок".encode() in response.data
    assert b">2<" in response.data
    assert "Записи по направлениям".encode() in response.data
    assert "Результаты посещений".encode() in response.data


def test_client_operation_is_written_to_persistent_action_log(client, app):
    response = client.post("/clients", data={
        "full_name": "Проверка Журнала", "phone": "+79998887766", "email": "audit@example.test"
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        entry = ActionLog.query.filter_by(action="create", entity_type="client", result="success").order_by(ActionLog.id.desc()).first()
        assert entry is not None
        assert entry.entity_id is not None
        assert "Проверка Журнала" in entry.new_values
        assert entry.actor == "Локальный пользователь"
