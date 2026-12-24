from datetime import date, datetime, time, timedelta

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
    assert "↺".encode("utf-8") in response.data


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
    client.post("/settings", data={"action": "creation_lock", "lock_account_creation": ""})
    response = client.post("/clients", data={
        "full_name": "Проверка Журнала", "phone": "+79998887766", "email": "audit@example.test"
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        entry = ActionLog.query.filter_by(action="create", entity_type="client", result="success").order_by(ActionLog.id.desc()).first()
        assert entry is not None
        assert entry.entity_id is not None
        assert "Проверка Журнала" in entry.new_values
        assert entry.actor == "fixture-admin"



def test_analytics_excludes_cancelled_bookings_from_occupancy(client, app):
    with app.app_context():
        trainer, client_one, subscription, first, _second, _booking = _make_schedule()
        client_two = Client(full_name="Отменивший запись", phone="+79991112234")
        db.session.add(client_two)
        db.session.flush()
        subscription_two = Subscription(
            client_id=client_two.id, plan_name="Тестовый",
            start_date=date.today() - timedelta(days=1),
            end_date=date.today() + timedelta(days=10),
            status="active", visit_limit=5, visits_used=0,
        )
        db.session.add(subscription_two)
        db.session.flush()
        db.session.add(Booking(
            client_id=client_two.id, subscription_id=subscription_two.id,
            training_id=first.id, status="cancelled",
        ))
        db.session.commit()

        from app.modules.analytics import build_analytics
        report = build_analytics(date.today(), date.today() + timedelta(days=1))

        assert report["bookings_count"] == 2
        assert report["cancelled_bookings"] == 1
        assert report["occupied_bookings"] == 1
        assert report["clients_count"] == 1
        assert report["occupancy_percent"] == 5.0
        assert report["trainer_rows"][0][1] == 2


def test_client_filters_can_be_combined_and_sorted(client, app):
    with app.app_context():
        trainer, first_client, subscription, first, _second, _booking = _make_schedule()
        another = Client(full_name="Яна БезАбонемента", phone="+79991112235")
        db.session.add(another)
        db.session.commit()
        first_client_id = first_client.id

    response = client.get("/clients?q=Иван&email=with&subscription_status=active&has_bookings=yes&sort=name_desc")
    assert response.status_code == 200
    assert "Иван Тестовый".encode() in response.data
    assert "Найдено: 1".encode() in response.data
    assert "Яна БезАбонемента".encode() not in response.data


def test_client_csv_export_uses_active_filters(client, app):
    with app.app_context():
        _make_schedule()
    response = client.get("/export/clients.csv?q=Иван&email=with")
    assert response.status_code == 200
    decoded = response.data.decode("utf-8-sig")
    assert "ФИО клиента" in decoded
    assert "Иван Тестовый" in decoded
    assert "Яна БезАбонемента" not in decoded


def test_action_log_supports_text_and_date_filters(client, app):
    with app.app_context():
        entry = ActionLog(
            occurred_at=datetime.combine(date.today(), time(12, 0)),
            action="update", entity_type="client", entity_id=777,
            result="success", actor="Тестовый оператор",
            old_values='{"name":"До"}', new_values='{"name":"После"}',
        )
        db.session.add(entry)
        db.session.commit()
    response = client.get(f"/logs?q=Тестовый&date_from={date.today().isoformat()}&date_to={date.today().isoformat()}")
    assert response.status_code == 200
    assert "Тестовый оператор".encode("utf-8") in response.data
    assert "После".encode("utf-8") in response.data


def test_action_log_csv_export_respects_filters(client, app):
    with app.app_context():
        db.session.add(ActionLog(
            occurred_at=datetime.combine(date.today(), time(12, 0)),
            action="update", entity_type="client", entity_id=778,
            result="success", actor="Оператор экспорта",
            old_values='{"name":"Старое"}', new_values='{"name":"Новое"}',
        ))
        db.session.commit()
    response = client.get(f"/export/logs.csv?q=Оператор&date_from={date.today().isoformat()}")
    assert response.status_code == 200
    data = response.data.decode("utf-8-sig")
    assert "Пользователь" in data
    assert "Оператор экспорта" in data
    assert "Новое" in data


def test_clients_xlsx_export_contains_russian_headers(client, app):
    with app.app_context():
        _make_schedule()
    response = client.get("/export/clients.xlsx")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    from io import BytesIO
    from openpyxl import load_workbook
    sheet = load_workbook(BytesIO(response.data), read_only=True).active
    assert sheet["B1"].value == "ФИО клиента"
    assert sheet["A2"].value == 1


def test_trainings_xlsx_export_respects_search_filter(client, app):
    with app.app_context():
        _make_schedule()
    response = client.get("/export/trainings.xlsx?q=продвинутая")
    assert response.status_code == 200
    from io import BytesIO
    from openpyxl import load_workbook
    sheet = load_workbook(BytesIO(response.data), read_only=True).active
    assert sheet.max_row == 2
    assert sheet["B2"].value == "Йога продвинутая"


def test_analytics_and_logs_xlsx_exports(client, app):
    with app.app_context():
        _make_schedule()
        db.session.add(ActionLog(
            occurred_at=datetime.combine(date.today(), time(12, 0)),
            action="update", entity_type="client", entity_id=779,
            result="success", actor="Excel тест",
            old_values='{"name":"До"}', new_values='{"name":"После"}',
        ))
        db.session.commit()
    analytics_response = client.get(f"/export/analytics.xlsx?date_from={date.today().isoformat()}&date_to={(date.today() + timedelta(days=1)).isoformat()}")
    logs_response = client.get("/export/logs.xlsx?q=Excel")
    assert analytics_response.status_code == 200
    assert logs_response.status_code == 200
    from io import BytesIO
    from openpyxl import load_workbook
    analytics_sheet = load_workbook(BytesIO(analytics_response.data), read_only=True).active
    logs_sheet = load_workbook(BytesIO(logs_response.data), read_only=True).active
    assert analytics_sheet["A1"].value == "Раздел"
    assert logs_sheet["G1"].value == "Пользователь"
    assert logs_sheet["G2"].value == "Excel тест"
