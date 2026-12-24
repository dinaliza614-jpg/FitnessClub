import csv
import io
import sqlite3
from datetime import date, time, timedelta

import pytest

from app import db
from app.models import Booking, Client, Subscription, Trainer, Training
from app.modules.data_tools import (
    preview_clients_csv, import_clients, bulk_update_bookings,
    create_backup, list_backups, restore_backup,
)


def csv_bytes(body):
    return body.encode("utf-8-sig")


def test_import_valid_csv_creates_clients(app):
    with app.app_context():
        rows = preview_clients_csv(csv_bytes("full_name,phone,email\nТест,79990000001,test1@example.test\n"))
        created, rejected = import_clients(rows)
        assert created == 1 and rejected == []
        assert Client.query.filter_by(phone="79990000001").one().full_name == "Тест"


def test_import_rejects_wrong_format(app):
    with app.app_context(), pytest.raises(ValueError):
        preview_clients_csv(b"not a csv")


def test_import_requires_columns(app):
    with app.app_context(), pytest.raises(ValueError):
        preview_clients_csv(csv_bytes("full_name,phone\nТест,79990000002\n"))


def test_import_repeat_does_not_duplicate(app):
    with app.app_context():
        raw = csv_bytes("full_name,phone,email\nПовтор,79990000003,repeat@example.test\n")
        rows = preview_clients_csv(raw)
        assert import_clients(rows)[0] == 1
        rows_again = preview_clients_csv(raw)
        assert rows_again[0]["valid"] is False
        assert import_clients(rows_again)[0] == 0
        assert Client.query.filter_by(phone="79990000003").count() == 1


def test_import_rejects_invalid_business_data(app):
    with app.app_context():
        rows = preview_clients_csv(csv_bytes("full_name,phone,email\n,79990000004,\n"))
        assert rows[0]["valid"] is False
        assert import_clients(rows)[0] == 0


def _booking():
    trainer = Trainer(full_name="Тренер")
    client = Client(full_name="Клиент", phone="79990000005")
    db.session.add_all([trainer, client])
    db.session.flush()
    subscription = Subscription(client_id=client.id, plan_name="Тест",
        start_date=date.today(), end_date=date.today()+timedelta(days=30),
        status="active", visit_limit=3, visits_used=0)
    db.session.add(subscription)
    db.session.flush()
    training = Training(trainer_id=trainer.id, title="Тренировка", training_date=date.today(),
        start_time=time(10), duration_minutes=60, capacity=5)
    db.session.add(training)
    db.session.flush()
    booking = Booking(client_id=client.id, subscription_id=subscription.id, training_id=training.id)
    db.session.add(booking)
    db.session.commit()
    return booking


def test_bulk_cancel_success(app):
    with app.app_context():
        booking = _booking()
        result = bulk_update_bookings([booking.id], "cancel", 1)
        assert result[0][1] is True
        assert db.session.get(Booking, booking.id).status == "cancelled"


def test_bulk_operation_rejects_missing_or_invalid_values(app):
    with app.app_context():
        with pytest.raises(ValueError):
            bulk_update_bookings([], "cancel", 1)
        with pytest.raises(ValueError):
            bulk_update_bookings([1], "delete_everything", 1)


def test_bulk_operation_reports_missing_booking(app):
    with app.app_context():
        result = bulk_update_bookings([98765], "cancel", 1)
        assert result == [(98765, False, "Запись не найдена.")]


def test_bulk_operation_checks_attendance_limit(app):
    with app.app_context():
        booking = _booking()
        booking.subscription.visits_used = 3
        db.session.commit()
        result = bulk_update_bookings([booking.id], "present", 1)
        assert result[0][1] is False
        assert booking.attendance is None


def test_backup_create_and_restore(app, tmp_path):
    with app.app_context():
        backup_dir = tmp_path / "backups"
        client = Client(full_name="До копии", phone="79990000006")
        db.session.add(client)
        db.session.commit()
        backup = create_backup(backup_dir)
        assert backup.exists()
        assert list_backups(backup_dir) == [backup]
        client.full_name = "После копии"
        db.session.commit()
        # Restore accepts only the configured database backups directory; test the helper against the default.
        from app.modules.data_tools import _database_path
        source = _database_path()
        target_dir = source.parent / "backups"
        target_dir.mkdir(exist_ok=True)
        actual_backup = create_backup()
        client.full_name = "Изменено после резервной копии"
        db.session.commit()
        restore_backup(actual_backup)
        db.session.remove()
        assert Client.query.filter_by(phone="79990000006").one().full_name == "После копии"



def test_oversized_upload_is_rejected_before_full_processing(client):
    response = client.post(
        "/data-tools",
        data={"file": (io.BytesIO(b"x" * (4 * 1024 * 1024)), "oversized.csv")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 413
    assert "3 МБ".encode("utf-8") in response.data


def test_backup_rejects_unknown_file(app, tmp_path):
    with app.app_context():
        with pytest.raises(ValueError):
            restore_backup(tmp_path / "fake.sqlite3")


def test_import_detects_duplicate_email_inside_file(app):
    with app.app_context():
        rows = preview_clients_csv(csv_bytes(
            "full_name,phone,email\nПервый,79990000007,same@example.test\nВторой,79990000008,same@example.test\n"
        ))
        assert rows[0]["valid"] is True
        assert rows[1]["valid"] is False
        assert "электронная почта" in rows[1]["error"]


def test_data_tools_screen_is_denied_to_visitor(app):
    from werkzeug.security import generate_password_hash
    from app.models import Employee
    with app.app_context():
        db.session.add(Employee(username="limited-visitor", password_hash=generate_password_hash("test-password"), role="visitor"))
        db.session.commit()
    client = app.test_client()
    client.post("/login", data={"username": "limited-visitor", "password": "test-password"})
    response = client.get("/data-tools")
    assert response.status_code == 403


def test_repository_valid_import_example_is_accepted(app):
    from pathlib import Path
    with app.app_context():
        sample = Path(__file__).resolve().parents[1] / "examples" / "import" / "clients_valid.csv"
        rows = preview_clients_csv(sample.read_bytes())
        assert len(rows) == 3
        assert all(row["valid"] for row in rows)


def test_repository_invalid_import_example_reports_each_bad_row(app):
    from pathlib import Path
    with app.app_context():
        sample = Path(__file__).resolve().parents[1] / "examples" / "import" / "clients_invalid.csv"
        rows = preview_clients_csv(sample.read_bytes())
        assert len(rows) == 4
        assert sum(not row["valid"] for row in rows) == 3


def test_restore_route_writes_audit_record(client, app):
    from app.models import ActionLog
    with app.app_context():
        backup = create_backup()
        filename = backup.name
    response = client.post("/data-tools/restore", data={"filename": filename}, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        entry = ActionLog.query.filter_by(action="backup_restore", entity_type="database").first()
        assert entry is not None
        assert filename in entry.new_values


def test_import_accepts_russian_column_names(app):
    with app.app_context():
        rows = preview_clients_csv(csv_bytes(
            "ФИО,Телефон,Электронная почта\nТестовый клиент,79990009998,test-russian@example.test\n"
        ))
        assert len(rows) == 1
        assert rows[0]["valid"] is True
        assert rows[0]["full_name"] == "Тестовый клиент"
