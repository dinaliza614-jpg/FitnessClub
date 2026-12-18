from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def create_app(config_object="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)
    db.init_app(app)

    from app import models  # noqa: F401
    from app.web import web, init_login

    app.register_blueprint(web)
    init_login(app)
    return app
