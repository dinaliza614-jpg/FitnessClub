from datetime import date, time, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from app.models import ActionLog, Booking, Client, Employee, Notification, Subscription, Trainer, Training


def login_as(client, username, password):
    client.get("/logout")
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def add_user(username, password="secure-pass-123", role="visitor", **kwargs):
    user = Employee(username=username, password_hash=generate_password_hash(password), role=role, **kwargs)
    db.session.add(user)
    db.session.commit()
    return user


def test_profile_rejects_duplicate_username(client, app):
    with app.app_context():
        add_user("occupied-login")
    response = client.post("/profile", data={
        "username": "occupied-login", "current_password": "test-password",
        "new_password": "", "confirm_password": "",
    }, follow_redirects=True)
    assert "Этот логин уже занят".encode() in response.data


def test_settings_requires_correct_current_password(client):
    response = client.post("/settings", data={
        "action": "change_password", "current_password": "wrong-password",
        "new_password": "new-password-123", "confirm_password": "new-password-123",
    }, follow_redirects=True)
    assert "Текущий пароль указан неверно".encode() in response.data


def test_settings_updates_password_and_stores_hash(client, app):
    response = client.post("/settings", data={
        "action": "change_password", "current_password": "test-password",
        "new_password": "new-password-123", "confirm_password": "new-password-123",
    }, follow_redirects=True)
    assert "Пароль успешно изменён".encode() in response.data
    with app.app_context():
        user = Employee.query.filter_by(username="fixture-admin").one()
        assert user.password_hash != "new-password-123"
        assert check_password_hash(user.password_hash, "new-password-123")


def test_settings_rejects_mismatched_new_password(client):
    response = client.post("/settings", data={
        "action": "change_password", "current_password": "test-password",
        "new_password": "new-password-123", "confirm_password": "different-password",
    }, follow_redirects=True)
    assert "не совпадают".encode() in response.data


def test_admin_can_create_account_with_client_or_trainer_link(client, app):
    client.post("/settings", data={"action": "creation_lock"})
    with app.app_context():
        trainer = Trainer(full_name="Связанный тренер", specialization="Йога")
        customer = Client(full_name="Связанный клиент", phone="+79990009991", email="linked@example.test")
        db.session.add_all([trainer, customer])
        db.session.commit()
        trainer_id, customer_id = trainer.id, customer.id
    response = client.post("/staff", data={
        "username": "linked-visitor", "password": "secure-pass-123", "role": "visitor",
        "client_id": str(customer_id), "trainer_id": "",
    }, follow_redirects=True)
    assert "Учётная запись создана".encode() in response.data
    with app.app_context():
        user = Employee.query.filter_by(username="linked-visitor").one()
        assert user.client_id == customer_id


def test_admin_user_search_and_account_statistics(client, app):
    with app.app_context():
        add_user("find-this-account", role="trainer")
    response = client.get("/staff?q=find-this-account&role=trainer&status=active")
    assert response.status_code == 200
    assert b"find-this-account" in response.data
    assert "Всего учётных записей".encode() in response.data


def test_role_change_creates_private_notification(client, app):
    client.post("/settings", data={"action": "creation_lock"})
    with app.app_context():
        target = add_user("role-target")
        target_id = target.id
    response = client.post(f"/staff/{target_id}/role", data={"role": "trainer"}, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        notice = Notification.query.filter_by(recipient_id=target_id, event_type="role_changed").one()
        assert "роль изменена" in notice.message.lower()


def test_visitor_sees_only_own_bookings(client, app):
    with app.app_context():
        own = Client(full_name="Мой клиент", phone="+79990009992", email="own@example.test")
        other = Client(full_name="Чужой клиент", phone="+79990009993", email="other@example.test")
        trainer = Trainer(full_name="Тренер расписания", specialization="Силовые")
        db.session.add_all([own, other, trainer])
        db.session.flush()
        sub1 = Subscription(client_id=own.id, plan_name="План 1", start_date=date.today(),
            end_date=date.today() + timedelta(days=30), status="active", visit_limit=10, visits_used=0)
        sub2 = Subscription(client_id=other.id, plan_name="План 2", start_date=date.today(),
            end_date=date.today() + timedelta(days=30), status="active", visit_limit=10, visits_used=0)
        training1 = Training(trainer_id=trainer.id, title="Моя тренировка", training_date=date.today() + timedelta(days=1),
            start_time=time(10), duration_minutes=60, capacity=10)
        training2 = Training(trainer_id=trainer.id, title="Чужая тренировка", training_date=date.today() + timedelta(days=2),
            start_time=time(11), duration_minutes=60, capacity=10)
        db.session.add_all([sub1, sub2, training1, training2])
        db.session.flush()
        db.session.add_all([
            Booking(client_id=own.id, subscription_id=sub1.id, training_id=training1.id),
            Booking(client_id=other.id, subscription_id=sub2.id, training_id=training2.id),
        ])
        user = add_user("own-visitor", client_id=own.id)
        db.session.commit()
    login_as(client, "own-visitor", "secure-pass-123")
    response = client.get("/my-bookings")
    assert response.status_code == 200
    assert "Моя тренировка".encode() in response.data
    assert "Чужая тренировка".encode() not in response.data


def test_unlinked_visitor_gets_safe_empty_personal_page(client, app):
    with app.app_context():
        add_user("unlinked-visitor")
    login_as(client, "unlinked-visitor", "secure-pass-123")
    response = client.get("/my-bookings")
    assert response.status_code == 200
    assert "не связана с карточкой клиента".encode() in response.data


def test_trainer_sees_only_assigned_training(client, app):
    with app.app_context():
        own = Trainer(full_name="Тренер А", specialization="Йога")
        other = Trainer(full_name="Тренер Б", specialization="Кардио")
        db.session.add_all([own, other])
        db.session.flush()
        db.session.add_all([
            Training(trainer_id=own.id, title="Только моя группа", training_date=date.today(),
                start_time=time(9), duration_minutes=60, capacity=10),
            Training(trainer_id=other.id, title="Чужая группа", training_date=date.today(),
                start_time=time(10), duration_minutes=60, capacity=10),
        ])
        add_user("assigned-trainer", role="trainer", trainer_id=own.id)
    login_as(client, "assigned-trainer", "secure-pass-123")
    response = client.get("/trainings")
    assert response.status_code == 200
    assert "Только моя группа".encode() in response.data
    assert "Чужая группа".encode() not in response.data


def test_trainer_cannot_mark_another_trainers_booking(client, app):
    with app.app_context():
        own = Trainer(full_name="Тренер А", specialization="Йога")
        other = Trainer(full_name="Тренер Б", specialization="Кардио")
        customer = Client(full_name="Клиент", phone="+79990009994")
        db.session.add_all([own, other, customer])
        db.session.flush()
        subscription = Subscription(client_id=customer.id, plan_name="План", start_date=date.today(),
            end_date=date.today() + timedelta(days=30), status="active", visit_limit=5, visits_used=0)
        training = Training(trainer_id=other.id, title="Чужое занятие", training_date=date.today(),
            start_time=time(12), duration_minutes=60, capacity=10)
        db.session.add_all([subscription, training])
        db.session.flush()
        booking = Booking(client_id=customer.id, subscription_id=subscription.id, training_id=training.id)
        db.session.add(booking)
        db.session.flush()
        booking_id = booking.id
        add_user("limited-trainer", role="trainer", trainer_id=own.id)
    login_as(client, "limited-trainer", "secure-pass-123")
    response = client.post("/attendance", data={"booking_id": str(booking_id), "status": "present"})
    assert response.status_code == 403


def test_notifications_are_private_and_mark_all_read(client, app):
    with app.app_context():
        first = add_user("notice-user")
        second = add_user("other-notice-user")
        db.session.add_all([
            Notification(recipient_id=first.id, event_type="booking_created", title="Моё", message="Для меня"),
            Notification(recipient_id=second.id, event_type="booking_cancelled", title="Не моё", message="Для другого"),
        ])
        db.session.commit()
        first_id = first.id
    login_as(client, "notice-user", "secure-pass-123")
    response = client.get("/notifications")
    assert "Моё".encode() in response.data
    assert "Не моё".encode() not in response.data
    client.post("/notifications/read-all")
    with app.app_context():
        assert Notification.query.filter_by(recipient_id=first_id, is_read=False).count() == 0


def test_booking_creation_notifies_linked_visitor_and_trainer(client, app):
    with app.app_context():
        customer = Client(full_name="Уведомляемый клиент", phone="+79990009995")
        trainer = Trainer(full_name="Тренер уведомлений", specialization="Йога")
        db.session.add_all([customer, trainer])
        db.session.flush()
        subscription = Subscription(client_id=customer.id, plan_name="План", start_date=date.today(),
            end_date=date.today() + timedelta(days=30), status="active", visit_limit=5, visits_used=0)
        training = Training(trainer_id=trainer.id, title="Уведомляемая тренировка", training_date=date.today() + timedelta(days=1),
            start_time=time(15), duration_minutes=60, capacity=10)
        db.session.add_all([subscription, training])
        db.session.flush()
        visitor = add_user("booking-notice-visitor", client_id=customer.id)
        trainer_user = add_user("booking-notice-trainer", role="trainer", trainer_id=trainer.id)
        visitor_id, trainer_user_id = visitor.id, trainer_user.id
        customer_id, subscription_id, training_id = customer.id, subscription.id, training.id
    response = client.post("/bookings", data={
        "client_id": str(customer_id), "subscription_id": str(subscription_id), "training_id": str(training_id)
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert Notification.query.filter_by(recipient_id=visitor_id, event_type="booking_created").count() == 1
        assert Notification.query.filter_by(recipient_id=trainer_user_id, event_type="booking_created").count() == 1


def test_blocking_account_creates_notification_and_prevents_login(client, app):
    with app.app_context():
        target = add_user("blocked-notice-user")
        target_id = target.id
    client.post(f"/staff/{target_id}/status")
    with app.app_context():
        assert Notification.query.filter_by(recipient_id=target_id, event_type="account_blocked").count() == 1
        assert db.session.get(Employee, target_id).is_active is False


def test_user_activity_page_is_restricted_to_main_admin(client, app):
    with app.app_context():
        target = add_user("activity-target")
        target_id = target.id
        add_user("activity-admin", role="admin")
    login_as(client, "activity-admin", "secure-pass-123")
    assert client.get(f"/staff/{target_id}/activity").status_code == 403


def test_notifications_survive_new_app_instance(client, app):
    with app.app_context():
        user = add_user("persistent-notice-user")
        db.session.add(Notification(recipient_id=user.id, event_type="training_assigned", title="Сохраняется", message="Проверка"))
        db.session.commit()
        user_id = user.id
        uri = app.config["SQLALCHEMY_DATABASE_URI"]
    from app import create_app
    class ReopenedConfig:
        TESTING = True
        SECRET_KEY = "test-key"
        SQLALCHEMY_DATABASE_URI = uri
        SQLALCHEMY_TRACK_MODIFICATIONS = False
    reopened = create_app(ReopenedConfig)
    with reopened.app_context():
        assert Notification.query.filter_by(recipient_id=user_id, title="Сохраняется").count() == 1



def test_logout_is_saved_in_user_activity_log(client, app):
    client.get("/logout")
    with app.app_context():
        assert ActionLog.query.filter_by(actor="fixture-admin", action="logout", entity_type="employee").count() == 1


def test_training_creation_notifies_linked_trainer(client, app):
    with app.app_context():
        trainer = Trainer(full_name="Тренер назначения", specialization="Пилатес")
        db.session.add(trainer)
        db.session.flush()
        trainer_id = trainer.id
        trainer_user = add_user("training-assigned-trainer", role="trainer", trainer_id=trainer_id)
        trainer_user_id = trainer_user.id
    response = client.post("/trainings", data={
        "title": "Новая тренировка для тренера",
        "trainer_id": str(trainer_id),
        "training_date": (date.today() + timedelta(days=2)).isoformat(),
        "start_time": "12:30",
        "duration_minutes": "60",
        "capacity": "12",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        notice = Notification.query.filter_by(recipient_id=trainer_user_id, event_type="training_assigned").one()
        assert "Новая тренировка для тренера" in notice.message


def test_booking_cancellation_notifies_linked_visitor(client, app):
    with app.app_context():
        customer = Client(full_name="Клиент отмены", phone="+79990009996")
        trainer = Trainer(full_name="Тренер отмены", specialization="Йога")
        db.session.add_all([customer, trainer])
        db.session.flush()
        subscription = Subscription(client_id=customer.id, plan_name="План", start_date=date.today(),
            end_date=date.today() + timedelta(days=30), status="active", visit_limit=5, visits_used=0)
        training = Training(trainer_id=trainer.id, title="Отменяемая тренировка", training_date=date.today() + timedelta(days=1),
            start_time=time(16), duration_minutes=60, capacity=10)
        db.session.add_all([subscription, training])
        db.session.flush()
        booking = Booking(client_id=customer.id, subscription_id=subscription.id, training_id=training.id)
        db.session.add(booking)
        db.session.flush()
        booking_id = booking.id
        visitor = add_user("cancel-notice-visitor", client_id=customer.id)
        visitor_id = visitor.id
    response = client.post(f"/bookings/{booking_id}/cancel", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert Notification.query.filter_by(recipient_id=visitor_id, event_type="booking_cancelled").count() == 1



def test_trainer_and_visitor_cannot_export_or_read_global_analytics(client, app):
    with app.app_context():
        trainer = Trainer(full_name="Тренер экспорта", specialization="Кардио")
        db.session.add(trainer)
        db.session.flush()
        add_user("export-trainer", role="trainer", trainer_id=trainer.id)
        add_user("export-visitor", role="visitor")
    login_as(client, "export-trainer", "secure-pass-123")
    assert client.get("/export/trainings.csv").status_code == 403
    assert client.get("/analytics").status_code == 403
    login_as(client, "export-visitor", "secure-pass-123")
    assert client.get("/export/clients.csv").status_code == 403
    assert client.get("/bookings").status_code == 403


def test_visitor_can_update_own_contact_details(client, app):
    with app.app_context():
        customer = Client(full_name="Старое Имя", phone="+79990008881", email="old@example.test")
        db.session.add(customer)
        db.session.flush()
        visitor = Employee(
            username="profile-visitor",
            password_hash=generate_password_hash("visitor-password"),
            role="visitor",
            client_id=customer.id,
        )
        db.session.add(visitor)
        db.session.commit()
        customer_id = customer.id
    login_as(client, "profile-visitor", "visitor-password")
    response = client.post("/profile", data={
        "full_name": "Новое Имя",
        "phone": "+79990008882",
        "email": "new@example.test",
        "username": "profile-visitor",
        "current_password": "visitor-password",
        "new_password": "",
        "confirm_password": "",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Профиль обновлён".encode("utf-8") in response.data
    with app.app_context():
        customer = db.session.get(Client, customer_id)
        assert customer.full_name == "Новое Имя"
        assert customer.phone == "+79990008882"
        assert customer.email == "new@example.test"


def test_visitor_profile_rejects_duplicate_contact_details(client, app):
    with app.app_context():
        own = Client(full_name="Свой", phone="+79990008883")
        other = Client(full_name="Другой", phone="+79990008884")
        db.session.add_all([own, other])
        db.session.flush()
        visitor = Employee(username="duplicate-contact-visitor", password_hash=generate_password_hash("visitor-password"), role="visitor", client_id=own.id)
        db.session.add(visitor)
        db.session.commit()
        own_id = own.id
    login_as(client, "duplicate-contact-visitor", "visitor-password")
    response = client.post("/profile", data={
        "full_name": "Свой",
        "phone": "+79990008884",
        "email": "",
        "username": "duplicate-contact-visitor",
        "current_password": "visitor-password",
        "new_password": "",
        "confirm_password": "",
    }, follow_redirects=True)
    assert "уже используется другим клиентом".encode("utf-8") in response.data
    with app.app_context():
        assert db.session.get(Client, own_id).phone == "+79990008883"



def test_main_admin_can_delete_linked_visitor_account_and_preserve_client(client, app):
    with app.app_context():
        customer = Client(full_name="Клиент для удаления аккаунта", phone="+79990009111")
        db.session.add(customer)
        db.session.flush()
        target = add_user("visitor-to-delete", client_id=customer.id)
        target_id, customer_id = target.id, customer.id
        db.session.add(Notification(
            recipient_id=target_id, event_type="booking_created",
            title="Уведомление", message="Тестовое уведомление",
        ))
        db.session.commit()

    response = client.post(f"/staff/{target_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert "Учётная запись «visitor-to-delete» удалена".encode() in response.data
    with app.app_context():
        assert db.session.get(Employee, target_id) is None
        assert db.session.get(Client, customer_id) is not None
        assert Notification.query.filter_by(recipient_id=target_id).count() == 0


def test_main_admin_can_delete_trainer_account_without_deleting_trainer_profile(client, app):
    with app.app_context():
        trainer = Trainer(full_name="Тренер для удаления аккаунта")
        db.session.add(trainer)
        db.session.flush()
        target = add_user("trainer-to-delete", role="trainer", trainer_id=trainer.id)
        target_id, trainer_id = target.id, trainer.id

    response = client.post(f"/staff/{target_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Employee, target_id) is None
        assert db.session.get(Trainer, trainer_id) is not None


def test_main_admin_cannot_delete_own_account(client, app):
    with app.app_context():
        admin_id = Employee.query.filter_by(username="fixture-admin").one().id
    response = client.post(f"/staff/{admin_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert "Нельзя удалить собственную учётную запись".encode() in response.data
    with app.app_context():
        assert db.session.get(Employee, admin_id) is not None


def test_deleting_user_preserves_attendance_history(client, app):
    from app.models import Attendance
    with app.app_context():
        customer = Client(full_name="Клиент истории", phone="+79990009112")
        trainer = Trainer(full_name="Тренер истории")
        db.session.add_all([customer, trainer])
        db.session.flush()
        subscription = Subscription(client_id=customer.id, plan_name="Тестовый",
            start_date=date.today(), end_date=date.today() + timedelta(days=30),
            status="active", visit_limit=5, visits_used=0)
        training = Training(trainer_id=trainer.id, title="Тестовая тренировка",
            training_date=date.today(), start_time=time(10), duration_minutes=60, capacity=5)
        db.session.add_all([subscription, training])
        db.session.flush()
        booking = Booking(client_id=customer.id, subscription_id=subscription.id, training_id=training.id)
        db.session.add(booking)
        db.session.flush()
        target = add_user("attendance-recorder")
        attendance = Attendance(booking_id=booking.id, status="present", recorded_by=target.id)
        db.session.add(attendance)
        db.session.commit()
        target_id, attendance_id = target.id, attendance.id
        acting_admin_id = Employee.query.filter_by(username="fixture-admin").one().id

    response = client.post(f"/staff/{target_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Employee, target_id) is None
        saved = db.session.get(Attendance, attendance_id)
        assert saved is not None
        assert saved.recorded_by == acting_admin_id
