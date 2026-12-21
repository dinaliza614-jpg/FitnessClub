from werkzeug.security import generate_password_hash

from app import db
from app.models import Employee


DEMO_PASSWORD = "Demo12345"
DEMO_ACCOUNTS = [
    ("demo_main_admin", "main_admin"),
    ("demo_admin", "admin"),
    ("demo_trainer", "trainer"),
    ("demo_visitor", "visitor"),
]


def test_demo_credentials_authenticate_and_roles_reach_expected_pages(client, app):
    with app.app_context():
        for username, role in DEMO_ACCOUNTS:
            db.session.add(
                Employee(
                    username=username,
                    password_hash=generate_password_hash(DEMO_PASSWORD),
                    role=role,
                    is_active=True,
                )
            )
        db.session.commit()

    for username, role in DEMO_ACCOUNTS:
        client.get("/logout")
        response = client.post(
            "/login",
            data={"username": username, "password": DEMO_PASSWORD},
            follow_redirects=False,
        )
        assert response.status_code == 302, username

        if role in {"main_admin", "admin"}:
            assert client.get("/").status_code == 200, username
            assert client.get("/clients").status_code == 200, username
        else:
            assert client.get("/trainings").status_code == 200, username
            assert client.get("/clients").status_code == 403, username
