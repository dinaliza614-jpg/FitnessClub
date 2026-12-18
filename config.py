import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-before-deployment")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/fitness_club")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
