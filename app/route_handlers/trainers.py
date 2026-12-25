"""HTTP routes for trainer records."""
from flask import flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash
from app import db
from app.models import Client, Employee, Trainer
from app.modules import trainers as trainer_service
from app.routes import bp, _audit

@bp.route("/trainers", methods=["GET", "POST"])
def trainers():
    if request.method == "POST":
        try:
            full_name, specialization = trainer_service.validate_trainer_data(
                request.form.get("full_name"), request.form.get("specialization")
            )
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            email = request.form.get("email", "").strip().lower() or None
            if len(username) < 3 or len(username) > 80:
                raise ValueError("Логин тренера должен содержать от 3 до 80 символов.")
            if len(password) < 8 or not any("a" <= ch.lower() <= "z" for ch in password) or not any("0" <= ch <= "9" for ch in password):
                raise ValueError("Пароль должен содержать не менее 8 символов, латинскую букву и цифру.")
            if email and ("@" not in email or "." not in email.rsplit("@", 1)[-1] or len(email) > 254):
                raise ValueError("Введите корректный адрес электронной почты или оставьте поле пустым.")
            if Employee.query.filter_by(username=username).first():
                raise ValueError("Такой логин уже используется.")
            if email and (Employee.query.filter_by(email=email).first() or Client.query.filter_by(email=email).first()):
                raise ValueError("Этот адрес электронной почты уже используется.")
            created = Trainer(full_name=full_name, specialization=specialization)
            db.session.add(created)
            db.session.flush()
            account = Employee(
                username=username,
                email=email,
                password_hash=generate_password_hash(password),
                role="trainer",
                trainer_id=created.id,
            )
            db.session.add(account)
            db.session.commit()
            _audit("create", "trainer", created.id, new_values={
                "full_name": created.full_name, "specialization": created.specialization,
                "username": username, "email": email, "account_id": account.id,
            })
            flash("Тренер и его учётная запись созданы. Теперь он может войти по логину или электронной почте.", "success")
            return redirect(url_for("web.trainers"))
        except ValueError as error:
            db.session.rollback()
            _audit("create", "trainer", result="error", new_values={"error": str(error)})
            flash(str(error), "error")
    query = request.args.get("q", "")
    return render_template("trainers.html", trainers=trainer_service.search_trainers(query), query=query)


@bp.route("/trainers/<int:trainer_id>/edit", methods=["GET", "POST"])
def edit_trainer(trainer_id):
    trainer = db.get_or_404(Trainer, trainer_id)
    if request.method == "POST":
        old = {"full_name": trainer.full_name, "specialization": trainer.specialization}
        try:
            trainer_service.update_trainer(trainer, request.form.get("full_name"), request.form.get("specialization"))
            _audit("update", "trainer", trainer.id, old_values=old,
                   new_values={"full_name": trainer.full_name, "specialization": trainer.specialization})
            flash("Данные тренера обновлены.", "success")
            return redirect(url_for("web.trainers"))
        except ValueError as error:
            db.session.rollback()
            _audit("update", "trainer", trainer.id, "error", old_values=old, new_values={"error": str(error)})
            flash(str(error), "error")
    return render_template("edit_trainer.html", trainer=trainer)


@bp.post("/trainers/<int:trainer_id>/delete")
def delete_trainer(trainer_id):
    trainer = db.get_or_404(Trainer, trainer_id)
    if trainer.trainings:
        _audit("delete", "trainer", trainer.id, "error", old_values={"full_name": trainer.full_name})
        flash("Нельзя удалить тренера, у которого есть занятия.", "error")
    else:
        old = {"full_name": trainer.full_name, "specialization": trainer.specialization}
        # Keep the trainer login, but detach it from the profile being removed.
        Employee.query.filter_by(trainer_id=trainer.id).update(
            {Employee.trainer_id: None}, synchronize_session=False
        )
        db.session.delete(trainer)
        db.session.commit()
        _audit("delete", "trainer", trainer_id, old_values=old)
        flash("Тренер удалён.", "success")
    return redirect(url_for("web.trainers"))
