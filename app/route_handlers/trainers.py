"""HTTP routes for trainer records."""
from flask import flash, redirect, render_template, request, url_for
from app import db
from app.models import Employee, Trainer
from app.modules import trainers as trainer_service
from app.routes import bp, _audit

@bp.route("/trainers", methods=["GET", "POST"])
def trainers():
    if request.method == "POST":
        try:
            created = trainer_service.create_trainer(request.form.get("full_name"), request.form.get("specialization"))
            _audit("create", "trainer", created.id, new_values={"full_name": created.full_name, "specialization": created.specialization})
            flash("Тренер добавлен.", "success")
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
