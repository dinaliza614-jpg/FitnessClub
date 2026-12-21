"""Create or repair the local demonstration accounts.

Run after init_db.py with: python seed_demo_accounts.py

Only the four accounts listed below are affected. Their password, role and
active status are synchronized each time this script is run.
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
                employee = Employee(username=username)
                db.session.add(employee)
                print(f"Создан: {username}")
            else:
                print(f"Обновлён: {username}")
            employee.password_hash = generate_password_hash(DEMO_PASSWORD)
            employee.role = role
            employee.is_active = True
        db.session.commit()
        print("Все тестовые аккаунты готовы.")
        print("Пароль для каждого: " + DEMO_PASSWORD)


if __name__ == "__main__":
    seed_demo_accounts()
