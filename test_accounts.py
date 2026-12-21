"""
ТЕСТОВЫЕ АККАУНТЫ FITNESS CLUB

Как запускать:
1. Открой этот файл в PyCharm.
2. Если нужно, измени логины, пароли или роли в DEMO_USERS.
3. Нажми зелёную кнопку Run.

Скрипт создаёт или обновляет только аккаунты из списка ниже.
Пароли сохраняются в базе в виде хеша.
"""

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Employee


# Можешь вручную менять логины, пароли и роли здесь.
# Формат: ("логин", "пароль", "роль")
DEMO_USERS = [
    ("demo_main_admin", "Demo12345", "main_admin"),
    ("demo_admin", "Demo12345", "admin"),
    ("demo_trainer", "Demo12345", "trainer"),
    ("demo_visitor", "Demo12345", "visitor"),
]


def run_demo_accounts():
    app = create_app()

    with app.app_context():
        # Создаём таблицы, если база ещё пустая.
        db.create_all()

        for username, password, role in DEMO_USERS:
            username = username.strip()

            if not username:
                print("Пропуск: логин не может быть пустым.")
                continue

            if not password:
                print(f"Пропуск {username}: пароль не может быть пустым.")
                continue

            if role not in {"main_admin", "admin", "trainer", "visitor"}:
                print(f"Пропуск {username}: неизвестная роль {role}.")
                continue

            user = Employee.query.filter_by(username=username).first()

            if user is None:
                user = Employee(username=username)
                db.session.add(user)
                action = "Создан"
            else:
                action = "Обновлён"

            user.password_hash = generate_password_hash(password)
            user.role = role
            user.is_active = True

            print(f"{action}: {username} | роль: {role}")

        db.session.commit()
        print("\nГотово. Тестовые аккаунты сохранены в базе данных.")


if __name__ == "__main__":
    run_demo_accounts()
