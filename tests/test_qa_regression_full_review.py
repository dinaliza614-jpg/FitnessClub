from datetime import date, time, timedelta

import pytest
from werkzeug.security import generate_password_hash

from app import db
from app.models import Client, Employee, Subscription, Trainer, Training


def _add_employee(username, role, **links):
    employee = Employee(
        username=username,
        password_hash=generate_password_hash("qa-password-123"),
        role=role,
        **links,
    )
    db.session.add(employee)
    db.session.commit()
    return employee


def _login(client, username):
    client.get("/logout")
    return client.post("/login", data={
        "username": username,
        "password": "qa-password-123" if username != "fixture-admin" else "test-password",
    })


@pytest.mark.parametrize("role", ["visitor", "trainer", "admin", "main_admin"])
def test_main_admin_can_delete_account_for_every_role(client, app, role):
    with app.app_context():
        target = _add_employee(f"delete-{role}", role)
        target_id = target.id

    response = client.post(f"/staff/{target_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert f"Учётная запись «delete-{role}» удалена".encode() in response.data
    with app.app_context():
        assert db.session.get(Employee, target_id) is None


def test_regular_admin_cannot_delete_user_account(client, app):
    with app.app_context():
        _add_employee("limited-admin", "admin")
    _login(client, "limited-admin")

    response = client.post("/staff/1/delete")

    assert response.status_code == 403


def test_main_admin_creates_subscription_and_database_keeps_it(client, app):
    with app.app_context():
        customer = Client(full_name="QA Клиент Абонемента", phone="+79990007801")
        db.session.add(customer)
        db.session.commit()
        customer_id = customer.id

    start = date.today()
    end = start + timedelta(days=30)
    response = client.post("/subscriptions", data={
        "client_id": str(customer_id),
        "plan_name": "QA 30 дней",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "visit_limit": "12",
    }, follow_redirects=True)

    assert response.status_code == 200
    assert "Абонемент добавлен".encode() in response.data
    with app.app_context():
        saved = Subscription.query.filter_by(client_id=customer_id, plan_name="QA 30 дней").one()
        assert saved.start_date == start
        assert saved.end_date == end
        assert saved.visit_limit == 12
        assert saved.visits_used == 0
        assert saved.status == "active"


@pytest.mark.parametrize("changes", [
    {"visit_limit": "0"},
    {"visit_limit": "-1"},
    {"visit_limit": "abc"},
    {"plan_name": "   "},
    {"end_date": "2026-01-01"},
    {"start_date": "not-a-date"},
])
def test_subscription_creation_rejects_invalid_values_without_saving(client, app, changes):
    with app.app_context():
        customer = Client(full_name="QA Невалидный Абонемент", phone="+79990007802")
        db.session.add(customer)
        db.session.commit()
        customer_id = customer.id

    start = date.today()
    payload = {
        "client_id": str(customer_id),
        "plan_name": "QA Проверка",
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=30)).isoformat(),
        "visit_limit": "10",
    }
    payload.update(changes)

    response = client.post("/subscriptions", data=payload, follow_redirects=True)

    assert response.status_code == 200
    assert "Абонемент добавлен".encode() not in response.data
    with app.app_context():
        assert Subscription.query.filter_by(client_id=customer_id).count() == 0


@pytest.mark.parametrize("role", ["trainer", "visitor"])
def test_non_manager_cannot_create_subscription(role, app):
    with app.app_context():
        customer = Client(full_name=f"QA {role}", phone=f"+7999000780{1 if role == 'trainer' else 3}")
        db.session.add(customer)
        db.session.flush()
        customer_id = customer.id
        if role == "trainer":
            trainer = Trainer(full_name="QA Trainer")
            db.session.add(trainer)
            db.session.flush()
            employee = _add_employee("qa-trainer-subscription", role, trainer_id=trainer.id)
            username = employee.username
        else:
            employee = _add_employee("qa-visitor-subscription", role, client_id=customer_id)
            username = employee.username

    test_client = app.test_client()
    _login(test_client, username)
    response = test_client.post("/subscriptions", data={
        "client_id": str(customer_id),
        "plan_name": "Запрещённый",
        "start_date": date.today().isoformat(),
        "end_date": (date.today() + timedelta(days=30)).isoformat(),
        "visit_limit": "10",
    })
    assert response.status_code == 403
    with app.app_context():
        assert Subscription.query.filter_by(plan_name="Запрещённый").count() == 0


def test_trainer_with_scheduled_training_cannot_be_deleted(client, app):
    with app.app_context():
        trainer = Trainer(full_name="QA Тренер с занятием")
        db.session.add(trainer)
        db.session.flush()
        training = Training(
            trainer_id=trainer.id,
            title="QA Тренировка",
            training_date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            duration_minutes=60,
            capacity=8,
        )
        db.session.add(training)
        db.session.commit()
        trainer_id = trainer.id

    response = client.post(f"/trainers/{trainer_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert "Нельзя удалить тренера".encode() in response.data
    with app.app_context():
        assert db.session.get(Trainer, trainer_id) is not None
        assert Training.query.filter_by(trainer_id=trainer_id).count() == 1
