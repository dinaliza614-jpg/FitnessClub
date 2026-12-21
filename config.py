import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-before-deployment")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///fitness_club.db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
