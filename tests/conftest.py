import pytest

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Employee


@pytest.fixture
def app(tmp_path):
    class TestConfig:
        TESTING = True
        WTF_CSRF_ENABLED = False
        SECRET_KEY = "test-key"
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'test.db'}"
        SQLALCHEMY_TRACK_MODIFICATIONS = False

    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        db.session.add(Employee(username="fixture-admin", password_hash=generate_password_hash("test-password"), role="main_admin"))
        db.session.commit()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    test_client = app.test_client()
    test_client.post("/login", data={"username": "fixture-admin", "password": "test-password"})
    return test_client
