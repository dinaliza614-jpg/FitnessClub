"""HTTP routes for analytics, exports and audit log."""
from datetime import date, timedelta
from flask import flash, redirect, render_template, request, url_for
from app import db
from app.models import ActionLog
from app.modules.analytics import build_analytics
from app.routes import bp, _audit, _csv_response

@bp.get("/analytics")
def analytics():
    today = date.today()
    try:
        date_from = date.fromisoformat(request.args.get("date_from", (today - timedelta(days=30)).isoformat()))
        date_to = date.fromisoformat(request.args.get("date_to", today.isoformat()))
        if date_from > date_to:
            raise ValueError("Начало периода не может быть позже окончания.")
    except ValueError as error:
        flash(str(error) or "Некорректный период.", "error")
        date_from, date_to = today - timedelta(days=30), today
    report = build_analytics(date_from, date_to)
    return render_template("analytics.html", report=report, date_from=date_from.isoformat(), date_to=date_to.isoformat())


@bp.get("/export/analytics.csv")
def export_analytics():
    today = date.today()
    try:
        date_from = date.fromisoformat(request.args.get("date_from", (today - timedelta(days=30)).isoformat()))
        date_to = date.fromisoformat(request.args.get("date_to", today.isoformat()))
        if date_from > date_to:
            raise ValueError("Начало периода не может быть позже окончания.")
    except ValueError as error:
        flash(str(error) or "Некорректный период.", "error")
        return redirect(url_for("web.analytics"))
    report = build_analytics(date_from, date_to)
    rows = [
        ["Период", f"{date_from:%d.%m.%Y} — {date_to:%d.%m.%Y}"],
        ["Показатель", "Значение"],
        ["Тренировок", report["trainings_count"]],
        ["Записей", report["bookings_count"]],
        ["Активных записей", report["active_bookings"]],
        ["Уникальных клиентов", report["clients_count"]],
        ["Посещено (включая опоздания)", report["attended_count"]],
        ["Отсутствий", report["absent_count"]],
        ["Загрузка мест, %", report["occupancy_percent"]],
        ["Занятых мест", report["occupied_bookings"]],
        ["Отменённых записей", report["cancelled_bookings"]],
        [],
        ["Категория тренировок", "Количество записей"],
        *report["category_rows"],
        [],
        ["Тренер", "Количество тренировок", "Количество записей"],
        *report["trainer_rows"],
        [],
        ["Статус посещения", "Количество"],
        *report["status_rows"],
    ]
    response = _csv_response("fitnessclub_analytics.csv", ["Показатель", "Значение"], rows)
    _audit("export", "analytics", new_values={"date_from": date_from, "date_to": date_to})
    return response


@bp.get("/logs")
def logs():
    statement = ActionLog.query
    action = request.args.get("action", "").strip()
    entity_type = request.args.get("entity_type", "").strip()
    result = request.args.get("result", "").strip()
    if action:
        statement = statement.filter(ActionLog.action == action)
    if entity_type:
        statement = statement.filter(ActionLog.entity_type == entity_type)
    if result in {"success", "error"}:
        statement = statement.filter(ActionLog.result == result)
    entries = statement.order_by(ActionLog.occurred_at.desc(), ActionLog.id.desc()).limit(500).all()
    return render_template("logs.html", entries=entries, filters=request.args,
        actions=[item[0] for item in db.session.query(ActionLog.action).distinct().order_by(ActionLog.action).all()],
        entity_types=[item[0] for item in db.session.query(ActionLog.entity_type).distinct().order_by(ActionLog.entity_type).all()])
