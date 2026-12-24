"""HTTP routes for analytics, exports and audit log."""
from datetime import date, datetime, time, timedelta
from sqlalchemy import or_
from flask import flash, redirect, render_template, request, url_for
from app import db
from app.models import ActionLog
from app.modules.analytics import build_analytics
from app.routes import bp, _audit, _csv_response, _audit_display, _audit_filter_labels
from app.modules.xlsx_export import xlsx_response


def _period_from_args():
    today = date.today()
    date_from = date.fromisoformat(request.args.get("date_from", (today - timedelta(days=30)).isoformat()))
    date_to = date.fromisoformat(request.args.get("date_to", today.isoformat()))
    if date_from > date_to:
        raise ValueError("Начало периода не может быть позже окончания.")
    return date_from, date_to


@bp.get("/analytics")
def analytics():
    try:
        date_from, date_to = _period_from_args()
    except ValueError as error:
        flash(str(error) or "Некорректный период.", "error")
        date_from, date_to = date.today() - timedelta(days=30), date.today()
    report = build_analytics(date_from, date_to)
    return render_template("analytics.html", report=report, date_from=date_from.isoformat(), date_to=date_to.isoformat())


@bp.get("/export/analytics.csv")
def export_analytics():
    try:
        date_from, date_to = _period_from_args()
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


def _filtered_logs():
    statement = ActionLog.query
    text_query = request.args.get("q", "").strip()
    action = request.args.get("action", "").strip()
    entity_type = request.args.get("entity_type", "").strip()
    result = request.args.get("result", "").strip()
    date_from_raw = request.args.get("date_from", "").strip()
    date_to_raw = request.args.get("date_to", "").strip()
    if text_query:
        pattern = f"%{text_query}%"
        statement = statement.filter(or_(
            ActionLog.actor.ilike(pattern), ActionLog.action.ilike(pattern),
            ActionLog.entity_type.ilike(pattern), ActionLog.old_values.ilike(pattern),
            ActionLog.new_values.ilike(pattern),
        ))
    if action:
        statement = statement.filter(ActionLog.action == action)
    if entity_type:
        statement = statement.filter(ActionLog.entity_type == entity_type)
    if result in {"success", "error", "partial"}:
        statement = statement.filter(ActionLog.result == result)
    if date_from_raw:
        start = date.fromisoformat(date_from_raw)
        statement = statement.filter(ActionLog.occurred_at >= datetime.combine(start, time.min))
    if date_to_raw:
        end = date.fromisoformat(date_to_raw) + timedelta(days=1)
        statement = statement.filter(ActionLog.occurred_at < datetime.combine(end, time.min))
    return statement.order_by(ActionLog.occurred_at.desc(), ActionLog.id.desc())


@bp.get("/logs")
def logs():
    try:
        statement = _filtered_logs()
        entries = statement.limit(500).all()
    except ValueError:
        flash("Проверьте формат дат фильтра журнала.", "error")
        return redirect(url_for("web.logs"))
    return render_template("logs.html", entries=[_audit_display(item) for item in entries], filters=request.args,
        actions=_audit_filter_labels([item[0] for item in db.session.query(ActionLog.action).distinct().order_by(ActionLog.action).all()], "action"),
        entity_types=_audit_filter_labels([item[0] for item in db.session.query(ActionLog.entity_type).distinct().order_by(ActionLog.entity_type).all()], "entity"))


@bp.get("/export/logs.csv")
def export_logs():
    try:
        entries = _filtered_logs().all()
    except ValueError:
        flash("Проверьте формат дат фильтра журнала.", "error")
        return redirect(url_for("web.logs"))
    display_rows = [_audit_display(item) for item in entries]
    rows = [[item.id, row["date"], row["action"], row["entity"], row["entity_id"],
             row["result"], row["actor"], row["old_details"], row["new_details"]]
            for item, row in zip(entries, display_rows)]
    response = _csv_response("fitnessclub_action_log.csv",
        ["№", "Дата и время", "Действие", "Раздел", "№ объекта",
         "Результат", "Пользователь", "До изменений", "После изменений"], rows)
    _audit("export", "action_log", new_values={"exported_rows": len(entries), "filters": request.args.to_dict()})
    return response


@bp.get("/export/analytics.xlsx")
def export_analytics_xlsx():
    try:
        date_from, date_to = _period_from_args()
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
    response = xlsx_response("fitnessclub_analytics.xlsx", "Аналитика", ["Раздел", "Значение"], rows)
    _audit("export", "analytics", new_values={"format": "xlsx", "date_from": date_from, "date_to": date_to})
    return response


@bp.get("/export/logs.xlsx")
def export_logs_xlsx():
    try:
        entries = _filtered_logs().all()
    except ValueError:
        flash("Проверьте формат дат фильтра журнала.", "error")
        return redirect(url_for("web.logs"))
    display_rows = [_audit_display(item) for item in entries]
    rows = [[item.id, row["date"], row["action"], row["entity"], row["entity_id"],
             row["result"], row["actor"], row["old_details"], row["new_details"]]
            for item, row in zip(entries, display_rows)]
    response = xlsx_response(
        "fitnessclub_action_log.xlsx", "Журнал действий",
        ["№", "Дата и время", "Действие", "Раздел", "№ объекта",
         "Результат", "Пользователь", "До изменений", "После изменений"], rows,
    )
    _audit("export", "action_log", new_values={"format": "xlsx", "exported_rows": len(entries), "filters": request.args.to_dict()})
    return response
