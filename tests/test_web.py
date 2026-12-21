from app import create_app, db


def test_home_page_opens():
    app = create_app()
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite://",
        SECRET_KEY="test-key",
    )
    with app.app_context():
        db.create_all()
        response = app.test_client().get("/")
        assert response.status_code == 200
        assert "Управляйте клубом".encode("utf-8") in response.data
        db.drop_all()
