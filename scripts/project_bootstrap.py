"""Подготовка локального окружения проекта для запуска из PyCharm."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = PROJECT_ROOT / ".venv"
REQUIREMENTS = PROJECT_ROOT / "requirements.txt"
MARKER = VENV_DIR / ".requirements.sha256"


def project_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def ensure_project_environment() -> Path:
    """Create the project's own venv and install dependencies once per requirements version."""
    python = project_python()

    if not python.exists():
        print("Создаю виртуальное окружение проекта .venv...", flush=True)
        subprocess.check_call(
            [sys.executable, "-m", "venv", str(VENV_DIR)],
            cwd=PROJECT_ROOT,
        )

    if not REQUIREMENTS.is_file():
        raise FileNotFoundError(
            f"Не найден {REQUIREMENTS}. Откройте в PyCharm папку проекта, "
            "в которой лежит requirements.txt."
        )

    digest = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    installed_digest = MARKER.read_text(encoding="utf-8").strip() if MARKER.exists() else ""

    if digest != installed_digest:
        print("Устанавливаю зависимости проекта из requirements.txt...", flush=True)
        subprocess.check_call(
            [str(python), "-m", "pip", "install", "--upgrade", "pip"],
            cwd=PROJECT_ROOT,
        )
        subprocess.check_call(
            [str(python), "-m", "pip", "install", "-r", str(REQUIREMENTS)],
            cwd=PROJECT_ROOT,
        )
        MARKER.write_text(digest, encoding="utf-8")

    # PyCharm may be configured with another project's interpreter.
    # Re-run this exact script with the interpreter inside this project.
    current = Path(sys.executable).resolve()
    expected = python.resolve()
    if current != expected:
        script = Path(sys.argv[0]).resolve()
        print("Переключаю запуск на Python из FitnessClub/.venv...", flush=True)
        os.execv(str(python), [str(python), str(script), *sys.argv[1:]])

    return python
