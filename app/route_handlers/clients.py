"""HTTP routes for client records."""
from datetime import date
from flask import abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy.exc import IntegrityError
from app import db
from app.models import Client, Employee, Subscription, Trainer, Training, Booking
from app.modules import clients as client_service
from app.routes import bp, _audit, _csv_response
from app.modules.xlsx_export import xlsx_response
from flask_login import current_user

@bp.get("/")
def dashboard():
    from flask_login import current_user
    if not current_user.is_authenticated:
        return redirect(url_for("web.register"))
    if current_user.role in {"trainer", "visitor"}:
        return redirect(url_for("web.trainings"))
    return render_template(
        "dashboard.html",
        clients_count=Client.query.filter(~Client.archive_record.has()).count(),
        trainers_count=Trainer.query.count(),
        subscriptions_count=Subscription.query.count(),
        trainings_count=Training.query.count(),
        bookings_count=Booking.query.count(),
    )



@bp.post("/clients")
def create_client():
    if current_user.role != "main_admin":
        abort(403)
    if session.get("lock_account_creation", True):
        flash("Создание карточек клиентов заблокировано в настройках. Сначала разрешите его там.", "error")
        return redirect(url_for("web.clients"))
    try:
        client = client_service.create_client(
            request.form.get("full_name"),
            request.form.get("phone"),
            request.form.get("email"),
        )
        _audit("create", "client", client.id, new_values={
            "full_name": client.full_name,
            "phone": client.phone,
            "email": client.email,
        })
        flash("Клиент добавлен.", "success")
    except (ValueError, IntegrityError) as error:
        db.session.rollback()
        message = str(error) if isinstance(error, ValueError) else "Клиент с такими контактными данными уже существует."
        flash(message, "error")
    return redirect(url_for("web.clients"))


@bp.get("/clients")
def clients():
    query, sort = client_service.client_query(request.args)
    rows = query.all()
    return render_template(
        "clients.html", clients=rows, filters=request.args, sort=sort, total_count=len(rows)
    )


@bp.route("/clients/<int:client_id>/edit", methods=["GET", "POST"])
def edit_client(client_id):
    client = db.get_or_404(Client, client_id)
    if client.archive_record:
        flash("Архивную карточку нельзя редактировать. Сначала восстановите её.", "error")
        return redirect(url_for("web.client_archive"))
    if request.method == "POST":
        old = {"full_name": client.full_name, "phone": client.phone, "email": client.email}
        try:
            client_service.update_client(client, request.form.get("full_name"),
                                         request.form.get("phone"), request.form.get("email"))
            new = {"full_name": client.full_name, "phone": client.phone, "email": client.email}
            _audit("update", "client", client.id, old_values=old, new_values=new)
            flash("Данные клиента обновлены.", "success")
            return redirect(url_for("web.clients"))
        except (ValueError, IntegrityError) as error:
            db.session.rollback()
            _audit("update", "client", client.id, "error", old_values=old, new_values={"error": str(error)})
            flash(str(error) if isinstance(error, ValueError) else "Клиент с такими контактными данными уже существует.", "error")
    return render_template("edit_client.html", client=client)


@bp.post("/clients/<int:client_id>/delete")
def delete_client(client_id):
    client = db.get_or_404(Client, client_id)
    if client.archive_record:
        flash("Сначала восстановите клиента из архива, затем можно удалить карточку при отсутствии связанных данных.", "error")
    elif client.bookings or client.subscriptions:
        _audit("delete", "client", client.id, "error", old_values={"full_name": client.full_name})
        flash("Нельзя удалить клиента с абонементами или записями.", "error")
    else:
        old = {"full_name": client.full_name, "phone": client.phone}
        # A client login is a separate account; unlink it before removing the empty client card.
        Employee.query.filter_by(client_id=client.id).update(
            {Employee.client_id: None}, synchronize_session=False
        )
        db.session.delete(client)
        db.session.commit()
        _audit("delete", "client", client_id, old_values=old)
        flash("Клиент удалён.", "success")
    return redirect(url_for("web.clients"))




@bp.get("/clients/archive")
def client_archive():
    query, sort = client_service.client_query({**request.args.to_dict(), "state": "archived"})
    rows = query.all()
    return render_template(
        "clients.html", clients=rows, filters=request.args, sort=sort,
        total_count=len(rows), archived=True
    )


@bp.post("/clients/<int:client_id>/archive")
def archive_client(client_id):
    client = db.get_or_404(Client, client_id)
    old_values = {"full_name": client.full_name, "phone": client.phone}
    try:
        record = client_service.archive_client(client, current_user.username)
        _audit("archive", "client", client.id, new_values={
            "archived_at": record.archived_at, "archived_by": record.archived_by
        })
        flash("Клиент перемещён в архив.", "success")
    except ValueError as error:
        db.session.rollback()
        _audit("archive", "client", client.id, "error", old_values=old_values, new_values={"error": str(error)})
        flash(str(error) if isinstance(error, ValueError) else "Не удалось выполнить операцию с карточкой клиента. Обновите страницу и попробуйте ещё раз.", "error")
    return redirect(url_for("web.clients"))


@bp.post("/clients/<int:client_id>/restore")
def restore_client(client_id):
    client = db.get_or_404(Client, client_id)
    archived_at = client.archive_record.archived_at if client.archive_record else None
    try:
        client_service.restore_client(client)
        _audit("restore", "client", client.id, old_values={"archived_at": archived_at},
               new_values={"state": "active"})
        flash("Клиент восстановлен из архива.", "success")
    except ValueError as error:
        db.session.rollback()
        _audit("restore", "client", client.id, "error",
               old_values={"archived_at": archived_at}, new_values={"error": str(error)})
        flash(str(error), "error")
    return redirect(url_for("web.client_archive"))


@bp.get("/export/clients.csv")
def export_clients():
    statement, _sort = client_service.client_query(request.args)
    rows = statement.all()
    response = _csv_response(
        "spisok_klientov.csv",
        ["№", "ФИО клиента", "Телефон", "Электронная почта"],
        [[item.id, item.full_name, item.phone, item.email or ""] for item in rows],
    )
    _audit("export", "client", new_values={
        "exported_rows": len(rows), "filters": request.args.to_dict()
    })
    return response


@bp.get("/export/clients.xlsx")
def export_clients_xlsx():
    statement, _sort = client_service.client_query(request.args)
    rows = statement.all()
    response = xlsx_response(
        "spisok_klientov.xlsx", "Клиенты",
        ["№", "ФИО клиента", "Телефон", "Электронная почта"],
        [[item.id, item.full_name, item.phone, item.email or ""] for item in rows],
    )
    _audit("export", "client", new_values={"format": "xlsx", "exported_rows": len(rows), "filters": request.args.to_dict()})
    return response
