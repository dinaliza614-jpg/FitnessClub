"""Trainer workspace for client lookup and individual appointments."""
from datetime import date, datetime, timedelta

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app import db
from app.models import Client, IndividualSession
from app.routes import bp, _audit


def _trainer_id():
    if not current_user.trainer_id:
        abort(403)
    return current_user.trainer_id


@bp.get("/trainer/clients")
def trainer_clients():
    _trainer_id()
    query = Client.query.filter(~Client.archive_record.has())
    search = (request.args.get("q") or "").strip()
    if search:
        query = query.filter(Client.full_name.ilike(f"%{search}%"))
    clients = query.order_by(Client.full_name).all()
    return render_template("trainer_clients.html", clients=clients, query=search)


@bp.route("/trainer/sessions", methods=["GET", "POST"])
def trainer_sessions():
    trainer_id = _trainer_id()
    if request.method == "POST":
        try:
            client_id = int(request.form.get("client_id", ""))
            client = db.get_or_404(Client, client_id)
            if client.archive_record:
                raise ValueError("Нельзя назначить встречу архивному клиенту.")
            session_date = date.fromisoformat(request.form.get("session_date", ""))
            start_time = datetime.strptime(request.form.get("start_time", ""), "%H:%M").time()
            duration = int(request.form.get("duration_minutes", "60"))
            note = (request.form.get("note") or "").strip() or None
            if session_date < date.today():
                raise ValueError("Нельзя назначить встречу на прошедшую дату.")
            if duration < 15 or duration > 240:
                raise ValueError("Длительность встречи должна быть от 15 до 240 минут.")
            if note and len(note) > 500:
                raise ValueError("Комментарий не должен превышать 500 символов.")
            new_start = datetime.combine(session_date, start_time)
            new_end = new_start + timedelta(minutes=duration)
            planned = IndividualSession.query.filter_by(
                trainer_id=trainer_id, session_date=session_date, status="planned"
            ).all()
            for item in planned:
                old_start = datetime.combine(item.session_date, item.start_time)
                old_end = old_start + timedelta(minutes=item.duration_minutes)
                if new_start < old_end and old_start < new_end:
                    raise ValueError("У вас уже назначена встреча на это время.")
            client_sessions = IndividualSession.query.filter_by(
                client_id=client.id, session_date=session_date, status="planned"
            ).all()
            for item in client_sessions:
                old_start = datetime.combine(item.session_date, item.start_time)
                old_end = old_start + timedelta(minutes=item.duration_minutes)
                if new_start < old_end and old_start < new_end:
                    raise ValueError("У клиента уже есть индивидуальная встреча в это время.")
            appointment = IndividualSession(
                trainer_id=trainer_id,
                client_id=client.id,
                session_date=session_date,
                start_time=start_time,
                duration_minutes=duration,
                note=note,
            )
            db.session.add(appointment)
            db.session.commit()
            _audit("create", "individual_session", appointment.id, new_values={
                "client_id": client.id, "trainer_id": trainer_id,
                "session_date": session_date, "start_time": start_time,
                "duration_minutes": duration,
            })
            flash("Индивидуальная встреча назначена.", "success")
            return redirect(url_for("web.trainer_sessions"))
        except (ValueError, TypeError) as error:
            db.session.rollback()
            flash(str(error) or "Проверьте данные встречи.", "error")
    clients = Client.query.filter(~Client.archive_record.has()).order_by(Client.full_name).all()
    sessions = IndividualSession.query.filter_by(trainer_id=trainer_id).order_by(
        IndividualSession.session_date.desc(), IndividualSession.start_time.desc()
    ).all()
    return render_template("trainer_sessions.html", clients=clients, sessions=sessions, today=date.today().isoformat())


@bp.post("/trainer/sessions/<int:session_id>/cancel")
def cancel_individual_session(session_id):
    trainer_id = _trainer_id()
    appointment = db.get_or_404(IndividualSession, session_id)
    if appointment.trainer_id != trainer_id:
        abort(403)
    if appointment.status == "planned":
        appointment.status = "cancelled"
        db.session.commit()
        _audit("cancel", "individual_session", appointment.id, new_values={"status": "cancelled"})
        flash("Индивидуальная встреча отменена.", "success")
    return redirect(url_for("web.trainer_sessions"))
