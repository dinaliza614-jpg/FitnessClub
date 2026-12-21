"""Create four local demonstration accounts for testing every application role.

Run once after init_db.py:
    python seed_demo_accounts.py

Demo passwords are for local coursework demonstrations only.
Change or remove these accounts before deploying the application publicly.
"""
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Employee


DEMO_PASSWORD = "Demo12345!"
DEMO_USERS = (
    ("demo_main_admin", "main_admin"),
    ("demo_admin", "admin"),
    ("demo_trainer", "trainer"),
    ("demo_visitor", "visitor"),
)


def seed_demo_accounts():
    app = create_app()
    with app.app_context():
        db.create_all()
        for username, role in DEMO_USERS:
            employee = Employee.query.filter_by(username=username).first()
            if employee is None:
                employee = Employee(
                    username=username,
                    password_hash=generate_password_hash(DEMO_PASSWORD),
                    role=role,
                    is_active=True,
                )
                db.session.add(employee)
                print(f"Создан аккаунт: {username} ({role})")
            else:
                print(f"Пропущен существующий аккаунт: {username}")
        db.session.commit()
        print("\nТестовые аккаунты готовы.")
        print(f"Пароль новых аккаунтов: {DEMO_PASSWORD}")
        print("Если аккаунт уже существовал, его пароль не изменялся.")


if __name__ == "__main__":
    seed_demo_accounts()
