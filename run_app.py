"""Единственная точка запуска FitnessClub из PyCharm."""

import os
os.environ["DATABASE_URL"] = "sqlite:///fitness_club.db"

from project_bootstrap import ensure_project_environment

ensure_project_environment()

import subprocess

from app import create_app
from demo_accounts import seed_demo_accounts
from project_bootstrap import PROJECT_ROOT, project_python


def main():
    app = create_app()
    # Аккаунты автоматически синхронизируются с той же БД, что использует сайт.
    seed_demo_accounts(app)

    command = [
        str(project_python()),
        "-m", "flask",
        "--app", "app:create_app",
        "run",
        "--debug",
        "--host", "127.0.0.1",
        "--port", "5000",
    ]
    print("\nСайт запущен: http://127.0.0.1:5000", flush=True)
    print("Аккаунты автоматически подготовлены. Пароль: Demo12345", flush=True)
    print("Для остановки нажмите Ctrl+C.\n", flush=True)
    subprocess.call(command, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    main()
