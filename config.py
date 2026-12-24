import os
from pathlib import Path

from dotenv import load_dotenv

# Load the same project .env file for both Flask CLI and standalone Run scripts.
load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-before-deployment")
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///fitness_club.db")
    # Render may provide the legacy postgres:// scheme; SQLAlchemy expects postgresql://.
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
