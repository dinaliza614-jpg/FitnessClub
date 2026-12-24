import re


def test_browser_post_requires_session_bound_csrf_token(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()

    page = client.get("/login")
    assert page.status_code == 200
    match = re.search(rb'<meta name="csrf-token" content="([^"]+)"', page.data)
    assert match is not None
    token = match.group(1).decode("utf-8")

    rejected = client.post("/login", data={
        "username": "fixture-admin",
        "password": "test-password",
    })
    assert rejected.status_code == 400

    accepted = client.post("/login", data={
        "username": "fixture-admin",
        "password": "test-password",
        "csrf_token": token,
    })
    assert accepted.status_code == 302
