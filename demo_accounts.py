"""
ТЕСТОВЫЕ АККАУНТЫ FITNESS CLUB

В PyCharm откройте этот файл и нажмите Run.
Перед запуском скрипт автоматически подготовит .venv проекта и установит зависимости.
Изменяйте логины, пароли и роли в списке DEMO_ACCOUNTS ниже.
"""

import os
os.environ["DATABASE_URL"] = "sqlite:///fitness_club.db"

from project_bootstrap import ensure_project_environment

ensure_project_environment()

from pathlib import Path

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Employee


# ИЗМЕНЯЙТЕ ЛОГИН, ПАРОЛЬ ИЛИ РОЛЬ ЗДЕСЬ.
# Допустимые роли: main_admin, admin, trainer, visitor.
DEMO_ACCOUNTS = [
    {"username": "demo_main_admin", "password": "Demo12345", "role": "main_admin"},
    {"username": "demo_admin", "password": "Demo12345", "role": "admin"},
    {"username": "demo_trainer", "password": "Demo12345", "role": "trainer"},
    {"username": "demo_visitor", "password": "Demo12345", "role": "visitor"},
]

ALLOWED_ROLES = {"main_admin", "admin", "trainer", "visitor"}


def main():
    app = create_app()
    with app.app_context():
        db.create_all()
        database = db.engine.url.database
        if database and database != ":memory:":
            database = str(Path(database).resolve())
        print(f"База данных приложения: {database or db.engine.url}")

        for account in DEMO_ACCOUNTS:
            username = account["username"].strip()
            password = account["password"]
            role = account["role"]
            if not username:
                raise ValueError("Логин не может быть пустым.")
            if len(password) < 8:
                raise ValueError(f"Пароль для {username} должен содержать минимум 8 символов.")
            if role not in ALLOWED_ROLES:
                raise ValueError(f"Недопустимая роль {role!r} у {username}.")

        try:
            for account in DEMO_ACCOUNTS:
                username = account["username"].strip()
                user = Employee.query.filter_by(username=username).first()
                action = "Создан" if user is None else "Обновлён"
                if user is None:
                    user = Employee(username=username)
                    db.session.add(user)

                user.password_hash = generate_password_hash(account["password"])
                user.role = account["role"]
                user.is_active = True
                print(f"{action}: {username} | роль: {account['role']}")

            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        print("\nГотово. Все четыре тестовые учётные записи созданы или обновлены.")
        print("Пароль для всех: Demo12345")
        print("Теперь запустите run_app.py кнопкой Run.")


if __name__ == "__main__":
    main()
