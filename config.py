import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "fitnessclub-local-dev-key")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///fitnessclub.db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
