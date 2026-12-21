import os
from pathlib import Path

from dotenv import load_dotenv

# Load the same project .env file for both Flask CLI and standalone Run scripts.
# This prevents demo accounts being written to a different SQLite database.
load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-before-deployment")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///fitness_club.db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
