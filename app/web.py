from datetime import date, datetime, time
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash
from app import db
from app.models import Attendance, Booking, Client, Employee, Subscription, Trainer, Training

web = Blueprint("web", __name__)


@web.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("web.dashboard"))
    if request.method == "POST":
        user = Employee.query.filter_by(username=request.form["username"]).first()
        if user and user.is_active and check_password_hash(user.password_hash, request.form["password"]):
            login_user(user)
            return redirect(url_for("web.dashboard"))
        flash("Неверный логин или пароль", "error")
    return render_template("login.html")


@web.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("web.login"))


@web.route("/")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        clients=Client.query.count(),
        trainers=Trainer.query.count(),
        trainings=Training.query.filter(Training.training_date >= date.today()).count(),
        bookings=Booking.query.filter_by(status="active").count(),
        upcoming=Training.query.filter(Training.training_date >= date.today()).order_by(Training.training_date, Training.start_time).limit(6).all(),
    )


@web.route("/clients", methods=["GET", "POST"])
@login_required
def clients():
    if request.method == "POST":
        client = Client(full_name=request.form["full_name"].strip(), phone=request.form["phone"].strip(), email=request.form.get("email", "").strip() or None)
        db.session.add(client)
        try:
            db.session.commit()
            flash("Клиент добавлен", "success")
        except Exception:
            db.session.rollback()
            flash("Не удалось добавить клиента. Проверьте телефон и почту: они должны быть уникальными.", "error")
        return redirect(url_for("web.clients"))
    return render_template("clients.html", clients=Client.query.order_by(Client.full_name).all())


@web.route("/trainers", methods=["GET", "POST"])
@login_required
def trainers():
    if request.method == "POST":
        db.session.add(Trainer(full_name=request.form["full_name"].strip(), specialization=request.form.get("specialization", "").strip()))
        db.session.commit()
        flash("Тренер добавлен", "success")
        return redirect(url_for("web.trainers"))
    return render_template("trainers.html", trainers=Trainer.query.order_by(Trainer.full_name).all())


@web.route("/trainings", methods=["GET", "POST"])
@login_required
def trainings():
    if request.method == "POST":
        try:
            item = Training(
                trainer_id=int(request.form["trainer_id"]),
                title=request.form["title"].strip(),
                training_date=date.fromisoformat(request.form["training_date"]),
                start_time=time.fromisoformat(request.form["start_time"]),
                duration_minutes=int(request.form["duration_minutes"]),
                capacity=int(request.form["capacity"]),
            )
            db.session.add(item)
            db.session.commit()
            flash("Тренировка добавлена", "success")
        except Exception:
            db.session.rollback()
            flash("Не удалось добавить тренировку. Проверьте введённые данные.", "error")
        return redirect(url_for("web.trainings"))
    items = Training.query.order_by(Training.training_date, Training.start_time).all()
    return render_template("trainings.html", trainings=items, trainers=Trainer.query.order_by(Trainer.full_name).all())


@web.route("/subscriptions", methods=["GET", "POST"])
@login_required
def subscriptions():
    if request.method == "POST":
        try:
            item = Subscription(
                client_id=int(request.form["client_id"]),
                plan_name=request.form["plan_name"].strip(),
                start_date=date.fromisoformat(request.form["start_date"]),
                end_date=date.fromisoformat(request.form["end_date"]),
                visit_limit=int(request.form["visit_limit"]) if request.form.get("visit_limit") else None,
            )
            db.session.add(item)
            db.session.commit()
            flash("Абонемент создан", "success")
        except Exception:
            db.session.rollback()
            flash("Не удалось создать абонемент. Проверьте даты и данные.", "error")
        return redirect(url_for("web.subscriptions"))
    return render_template("subscriptions.html", subscriptions=Subscription.query.order_by(Subscription.end_date).all(), clients=Client.query.order_by(Client.full_name).all())


@web.route("/bookings", methods=["GET", "POST"])
@login_required
def bookings():
    if request.method == "POST":
        try:
            item = Booking(client_id=int(request.form["client_id"]), subscription_id=int(request.form["subscription_id"]), training_id=int(request.form["training_id"]))
            db.session.add(item)
            db.session.commit()
            flash("Клиент записан на тренировку", "success")
        except Exception:
            db.session.rollback()
            flash("Не удалось записать клиента. Проверьте абонемент и наличие свободных мест.", "error")
        return redirect(url_for("web.bookings"))
    return render_template("bookings.html", bookings=Booking.query.order_by(Booking.created_at.desc()).all(), clients=Client.query.order_by(Client.full_name).all(), subscriptions=Subscription.query.filter_by(status="active").all(), trainings=Training.query.filter(Training.training_date >= date.today()).order_by(Training.training_date).all())


@web.route("/attendance/<int:booking_id>", methods=["POST"])
@login_required
def attendance(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if not booking.attendance:
        record = Attendance(booking_id=booking.id, status=request.form["status"], recorded_by=current_user.id)
        db.session.add(record)
        if request.form["status"] in ("present", "late"):
            booking.subscription.visits_used += 1
        booking.status = "attended" if request.form["status"] in ("present", "late") else "missed"
        db.session.commit()
        flash("Посещение сохранено", "success")
    else:
        flash("Посещение уже было отмечено", "error")
    return redirect(url_for("web.bookings"))


def init_login(app):
    login_manager = LoginManager()
    login_manager.login_view = "web.login"
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Employee, int(user_id))
