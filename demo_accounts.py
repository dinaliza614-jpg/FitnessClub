"""
Демонстрационные учётные записи FitnessClub.

Как запустить:
1. Откройте этот файл в PyCharm.
2. Нажмите зелёный треугольник Run рядом с demo_accounts.py.
3. Скрипт создаст или обновит только перечисленные ниже аккаунты.

Чтобы поменять логин, пароль или роль, отредактируйте DEMO_ACCOUNTS.
Пароли сохраняются в базе только в виде хеша.
"""

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Employee


# РЕДАКТИРУЙТЕ ДАННЫЕ НИЖЕ.
# Допустимые роли: main_admin, admin, trainer, visitor.
DEMO_ACCOUNTS = [
    {
        "username": "demo_main_admin",
        "password": "FitClub2026",
        "role": "main_admin",
    },
    {
        "username": "demo_admin",
        "password": "FitClub2026",
        "role": "admin",
    },
    {
        "username": "demo_trainer",
        "password": "FitClub2026",
        "role": "trainer",
    },
    {
        "username": "demo_visitor",
        "password": "FitClub2026",
        "role": "visitor",
    },
]

ALLOWED_ROLES = {"main_admin", "admin", "trainer", "visitor"}


def main():
    app = create_app()

    with app.app_context():
        print("База данных:", db.engine.url.render_as_string(hide_password=True))
        db.create_all()

        for account in DEMO_ACCOUNTS:
            username = account["username"].strip()
            password = account["password"]
            role = account["role"]

            if not username:
                raise ValueError("Логин не может быть пустым.")
            if len(password) < 8:
                raise ValueError(
                    f"Пароль аккаунта {username} должен содержать минимум 8 символов."
                )
            if role not in ALLOWED_ROLES:
                raise ValueError(
                    f"Неизвестная роль {role!r} у аккаунта {username}."
                )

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

            print(f"{action}: {username} | роль: {role} | пароль: {password}")

        db.session.commit()
        print("\nГотово! Тестовые аккаунты сохранены в базе данных.")
        print("Если сайт уже запущен, обновите страницу входа и попробуйте войти.")


if __name__ == "__main__":
    main()
