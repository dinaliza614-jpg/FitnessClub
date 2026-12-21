"""Запуск FitnessClub из PyCharm кнопкой Run."""

import os
os.environ["DATABASE_URL"] = "sqlite:///fitness_club.db"

from project_bootstrap import ensure_project_environment

ensure_project_environment()

import subprocess

from app import create_app, db
from project_bootstrap import PROJECT_ROOT, project_python


def main():
    app = create_app()
    with app.app_context():
        db.create_all()

    command = [
        str(project_python()),
        "-m",
        "flask",
        "--app",
        "app:create_app",
        "run",
        "--debug",
        "--host",
        "127.0.0.1",
        "--port",
        "5000",
    ]
    print("\nFitnessClub запущен: http://127.0.0.1:5000", flush=True)
    print("Для остановки нажмите Ctrl+C в этом окне.\n", flush=True)
    subprocess.call(command, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    main()
