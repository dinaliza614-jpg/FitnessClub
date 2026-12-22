from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

"""Create an idempotent demonstration dataset with 30 clients and trainings."""
from datetime import date, time, timedelta

from app import create_app, db
from app.models import Booking, Client, Subscription, Trainer, Training


def seed():
    app = create_app()
    with app.app_context():
        trainers = Trainer.query.order_by(Trainer.id).limit(4).all()
        while len(trainers) < 4:
            number = len(trainers) + 1
            trainer = Trainer(full_name=f"Демо-тренер {number}", specialization=["Йога", "Силовые", "Кардио", "Пилатес"][number - 1])
            db.session.add(trainer)
            db.session.flush()
            trainers.append(trainer)

        clients = []
        for number in range(1, 31):
            phone = f"+7999000{number:04d}"
            client = Client.query.filter_by(phone=phone).first()
            if client is None:
                client = Client(full_name=f"Демо-клиент {number:02d}", phone=phone, email=f"demo{number:02d}@example.test")
                db.session.add(client)
                db.session.flush()
            clients.append(client)

        today = date.today()
        subscriptions = []
        for number, client in enumerate(clients, 1):
            subscription = Subscription.query.filter_by(client_id=client.id, plan_name="Демо-абонемент").first()
            if subscription is None:
                subscription = Subscription(client_id=client.id, plan_name="Демо-абонемент",
                    start_date=today - timedelta(days=30), end_date=today + timedelta(days=180),
                    status="active", visit_limit=12, visits_used=0)
                db.session.add(subscription)
                db.session.flush()
            subscriptions.append(subscription)

        for number in range(1, 31):
            training_date = today + timedelta(days=(number % 15) - 7)
            title = ["Йога", "Силовая тренировка", "Кардио", "Пилатес", "Функциональный тренинг"][(number - 1) % 5]
            trainer = trainers[(number - 1) % len(trainers)]
            training = Training.query.filter_by(title=title, training_date=training_date,
                start_time=time(9 + (number % 8), 0), trainer_id=trainer.id).first()
            if training is None:
                training = Training(trainer_id=trainer.id, title=title, training_date=training_date,
                    start_time=time(9 + (number % 8), 0), duration_minutes=60, capacity=10 + number % 6)
                db.session.add(training)
                db.session.flush()
            client = clients[(number - 1) % len(clients)]
            if Booking.query.filter_by(client_id=client.id, training_id=training.id).first() is None:
                db.session.add(Booking(client_id=client.id, subscription_id=subscriptions[number - 1].id,
                    training_id=training.id, status="active"))

        db.session.commit()
        print("Демо-данные готовы: 30 клиентов, 4 тренера, 30 тренировочных слотов и абонементы.")


if __name__ == "__main__":
    seed()
