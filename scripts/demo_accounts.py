"""
Тестовые учётные записи FitnessClub.

Можно запустить этот файл отдельно кнопкой Run.
run_app.py также автоматически создаёт/обновляет эти учётные записи перед запуском сайта.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_DIR = PROJECT_ROOT / "instance"
DATABASE_DIR.mkdir(exist_ok=True)
DATABASE_FILE = DATABASE_DIR / "fitness_club.db"
os.environ["DATABASE_URL"] = f"sqlite:///{DATABASE_FILE.as_posix()}"

# Меняйте логины, пароли и роли здесь.
# Допустимые роли: main_admin, admin, trainer, visitor.
DEMO_ACCOUNTS = [
    {"username": "demo_main_admin", "password": "Demo12345", "role": "main_admin"},
    {"username": "demo_admin", "password": "Demo12345", "role": "admin"},
    {"username": "demo_trainer", "password": "Demo12345", "role": "trainer"},
    {"username": "demo_visitor", "password": "Demo12345", "role": "visitor"},
]
ALLOWED_ROLES = {"main_admin", "admin", "trainer", "visitor"}
ROLE_LABELS = {"main_admin": "Главный администратор", "admin": "Администратор", "trainer": "Тренер", "visitor": "Посетитель"}


def seed_demo_accounts(app):
    """Create or refresh demo users in the exact database used by this app."""
    from werkzeug.security import check_password_hash, generate_password_hash

    from app import db
    from app.models import Employee
    from sqlalchemy import inspect, text

    with app.app_context():
        db.create_all()
        # create_all() does not add columns to an existing SQLite table.
        columns = {column["name"] for column in inspect(db.engine).get_columns("employees")}
        if "client_id" not in columns:
            db.session.execute(text("ALTER TABLE employees ADD COLUMN client_id INTEGER REFERENCES clients(id)"))
        if "trainer_id" not in columns:
            db.session.execute(text("ALTER TABLE employees ADD COLUMN trainer_id INTEGER REFERENCES trainers(id)"))
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_employees_client_id ON employees(client_id) WHERE client_id IS NOT NULL"))
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_employees_trainer_id ON employees(trainer_id) WHERE trainer_id IS NOT NULL"))
        db.session.commit()
        print(f"База данных приложения: {DATABASE_FILE.resolve()}", flush=True)

        usernames = [item["username"].strip() for item in DEMO_ACCOUNTS]
        if len(usernames) != len(set(usernames)):
            raise ValueError("В DEMO_ACCOUNTS обнаружены повторяющиеся логины.")

        for account in DEMO_ACCOUNTS:
            username = account["username"].strip()
            password = account["password"]
            role = account["role"]
            if len(username) < 3:
                raise ValueError(f"Логин {username!r} должен содержать минимум 3 символа.")
            if len(password) < 8:
                raise ValueError(f"Пароль для {username} должен содержать минимум 8 символов.")
            if role not in ALLOWED_ROLES:
                raise ValueError(f"Для учётной записи {username} указана недопустимая роль.")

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
                print(f"{action}: {username} | роль: {ROLE_LABELS[account['role']]}", flush=True)
            db.session.commit()

            # Проверяем фактические данные, записанные в ту же БД.
            for account in DEMO_ACCOUNTS:
                user = Employee.query.filter_by(username=account["username"].strip()).one()
                if not user.is_active or user.role != account["role"]:
                    raise RuntimeError(f"Не удалось подтвердить роль/активность {user.username}.")
                if not check_password_hash(user.password_hash, account["password"]):
                    raise RuntimeError(f"Не удалось подтвердить пароль учётной записи {user.username}.")
        except Exception:
            db.session.rollback()
            raise

        print("Проверка пройдена: все четыре учётной записи активны, роли и пароли совпадают.", flush=True)


def main():
    from scripts.project_bootstrap import ensure_project_environment

    ensure_project_environment()
    from app import create_app

    app = create_app()
    seed_demo_accounts(app)
    print("Готово. Запустите run_app.py для запуска сайта.", flush=True)


if __name__ == "__main__":
    main()
