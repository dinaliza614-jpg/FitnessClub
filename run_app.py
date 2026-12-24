"""Единственная точка запуска FitnessClub из PyCharm."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DATABASE_DIR = PROJECT_ROOT / "instance"
DATABASE_DIR.mkdir(exist_ok=True)
DATABASE_FILE = DATABASE_DIR / "fitness_club.db"

# Абсолютный путь исключает ситуацию, когда скрипт и Flask CLI открывают
# разные SQLite-файлы из-за разной текущей рабочей папки.
os.environ["DATABASE_URL"] = f"sqlite:///{DATABASE_FILE.as_posix()}"

from scripts.project_bootstrap import ensure_project_environment

ensure_project_environment()

import subprocess

from app import create_app
from scripts.demo_accounts import seed_demo_accounts
from scripts.project_bootstrap import project_python


def main():
    port = os.getenv("FITNESSCLUB_PORT", "5001")
    app = create_app()
    seed_demo_accounts(app)

    command = [
        str(project_python()),
        "-m", "flask",
        "--app", "app:create_app",
        "run",
        "--debug",
        "--no-reload",
        "--host", "127.0.0.1",
        "--port", port,
    ]
    print("\nПроверка завершена: демонстрационные учётные записи подготовлены.", flush=True)
    print(f"Сайт: http://127.0.0.1:{port}", flush=True)
    print("Для остановки нажмите Stop в PyCharm.\n", flush=True)
    subprocess.call(command, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    main()
