from flask import Flask, jsonify, render_template
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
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
    if app.config.get("MAX_CONTENT_LENGTH") is None:
        app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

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

    # Replace only the login view; registration and all other routes remain unchanged.
    from app.login_auth import login
    app.view_functions["web.login"] = login

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.get("/healthz")
    def health_check():
        return jsonify(status="ok"), 200

    @app.errorhandler(400)
    def bad_request(_error):
        return render_template(
            "error.html",
            title="Не удалось обработать запрос",
            message="Проверьте введённые данные и попробуйте ещё раз.",
        ), 400

    @app.errorhandler(401)
    def unauthorized(_error):
        return render_template(
            "error.html",
            title="Требуется вход",
            message="Войдите в систему, чтобы продолжить.",
        ), 401

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template(
            "error.html",
            title="Доступ запрещён",
            message="У вас нет прав для просмотра этого раздела.",
        ), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template(
            "error.html",
            title="Страница не найдена",
            message="Такой страницы нет. Проверьте адрес или вернитесь в приложение.",
        ), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return render_template(
            "error.html",
            title="Действие недоступно",
            message="Эту операцию нельзя выполнить на выбранной странице.",
        ), 405

    @app.errorhandler(413)
    def request_too_large(_error):
        return render_template(
            "error.html",
            title="Файл слишком большой",
            message="Размер запроса превышает допустимый предел 3 МБ.",
        ), 413

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return render_template(
            "error.html",
            title="Не удалось открыть страницу",
            message="Произошла непредвиденная ошибка. Обновите страницу или попробуйте позже.",
        ), 500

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
