import os
from pathlib import Path

from dotenv import load_dotenv

# Load the same project .env file for both Flask CLI and standalone Run scripts.
load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)


class Config:
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///fitness_club.db")
    # Render may provide the legacy postgres:// scheme; SQLAlchemy expects postgresql://.
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY:
        if not SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
            raise RuntimeError(
                "SECRET_KEY must be configured in the environment for non-local deployments."
            )
        SECRET_KEY = "fitnessclub-local-development-key-only"

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = not SQLALCHEMY_DATABASE_URI.startswith("sqlite")
