from datetime import date, time

from app import db
from app.models import Booking, Client, Subscription, SubscriptionFreeze, Trainer, Training


def test_freeze_extends_subscription_and_prevents_booking_during_frozen_period(client, app):
    with app.app_context():
        customer = Client(full_name="Клиент Заморозки", phone="+79990009991")
        trainer = Trainer(full_name="Тренер Заморозки")
        db.session.add_all([customer, trainer])
        db.session.flush()
        subscription = Subscription(
            client_id=customer.id,
            plan_name="Годовой",
            start_date=date(2026, 1, 1),
            end_date=date(2027, 1, 1),
            status="active",
            visit_limit=12,
            visits_used=0,
        )
        training = Training(
            trainer_id=trainer.id,
            title="Тренировка на заморозке",
            training_date=date(2026, 12, 23),
            start_time=time(10, 0),
            duration_minutes=60,
            capacity=10,
        )
        db.session.add_all([subscription, training])
        db.session.commit()
        subscription_id = subscription.id
        customer_id = customer.id
        training_id = training.id

    response = client.post(
        f"/subscriptions/{subscription_id}/freeze",
        data={"start_date": "2026-12-22", "end_date": "2026-12-24"},
        follow_redirects=True,
    )
    assert "Заморозка оформлена".encode() in response.data

    with app.app_context():
        subscription = db.session.get(Subscription, subscription_id)
        assert subscription.end_date == date(2027, 1, 4)
        assert SubscriptionFreeze.query.filter_by(subscription_id=subscription_id).count() == 1

    response = client.post(
        "/bookings",
        data={
            "client_id": customer_id,
            "subscription_id": subscription_id,
            "training_id": training_id,
        },
        follow_redirects=True,
    )
    assert "на заморозке".encode() in response.data
    with app.app_context():
        assert Booking.query.count() == 0


def test_overlapping_subscription_freeze_is_rejected(client, app):
    with app.app_context():
        customer = Client(full_name="Повторная Заморозка", phone="+79990009992")
        db.session.add(customer)
        db.session.flush()
        subscription = Subscription(
            client_id=customer.id,
            plan_name="Месячный",
            start_date=date(2026, 1, 1),
            end_date=date(2027, 1, 1),
            status="active",
            visit_limit=None,
            visits_used=0,
        )
        db.session.add(subscription)
        db.session.flush()
        db.session.add(SubscriptionFreeze(
            subscription_id=subscription.id,
            start_date=date(2026, 12, 22),
            end_date=date(2026, 12, 24),
            status="active",
        ))
        db.session.commit()
        subscription_id = subscription.id

    response = client.post(
        f"/subscriptions/{subscription_id}/freeze",
        data={"start_date": "2026-12-24", "end_date": "2026-12-26"},
        follow_redirects=True,
    )
    assert "пересекается".encode() in response.data
    with app.app_context():
        assert SubscriptionFreeze.query.filter_by(subscription_id=subscription_id).count() == 1
