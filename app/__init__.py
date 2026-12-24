from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "web.login"
login_manager.login_message = "Войдите в систему, чтобы продолжить."
login_manager.login_message_category = "error"


def _enable_sqlite_foreign_keys(connection, _record):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_app(config_object="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)
    db.init_app(app)
    login_manager.init_app(app)

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        with app.app_context():
            event.listen(db.engine, "connect", _enable_sqlite_foreign_keys)

    from app import models
    from app.models import Employee

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Employee, int(user_id))

    from app.routes import bp
    app.register_blueprint(bp)

    @app.context_processor
    def inject_user_notifications():
        from flask_login import current_user
        from app.models import Notification
        unread = 0
        recent = []
        if current_user.is_authenticated:
            unread = Notification.query.filter_by(recipient_id=current_user.id, is_read=False).count()
            recent = Notification.query.filter_by(recipient_id=current_user.id).order_by(
                Notification.created_at.desc(), Notification.id.desc()
            ).limit(5).all()
        return {"unread_notifications": unread, "recent_notifications": recent}

    return app
