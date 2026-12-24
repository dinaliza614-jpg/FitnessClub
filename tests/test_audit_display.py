from datetime import datetime

from app.models import ActionLog
from app.routes import _audit_display


def make_log(action, entity_type, new_values, result="success"):
    return ActionLog(
        occurred_at=datetime(2026, 12, 24, 12, 0, 0),
        action=action,
        entity_type=entity_type,
        entity_id=7,
        result=result,
        actor="demo_main_admin",
        new_values=new_values,
    )


def test_account_status_change_is_displayed_in_plain_russian():
    row = _audit_display(make_log(
        "account_status_change",
        "employee",
        '{"is_active": false}',
    ))
    assert row["action"] == "Изменение доступа"
    assert row["entity"] == "Учётная запись"
    assert row["result"] == "Успешно"
    assert row["details"] == "Доступ к учётной записи: Нет"


def test_booking_actions_and_statuses_are_translated():
    row = _audit_display(make_log(
        "create_or_reactivate",
        "booking",
        '{"status": "active"}',
    ))
    assert row["action"] == "Запись на тренировку"
    assert row["details"] == "Статус: Активна"


def test_bulk_action_details_do_not_show_python_syntax():
    row = _audit_display(make_log(
        "bulk_cancel",
        "booking",
        "[(12, True, 'Выполнено.'), (13, False, 'Запись не активна.')]",
        result="partial",
    ))
    assert row["action"] == "Массовая отмена записей"
    assert row["result"] == "Частично выполнено"
    assert "Запись №12: Выполнено" in row["details"]
    assert "Запись №13: Отклонено" in row["details"]
    assert "True" not in row["details"]
    assert "False" not in row["details"]



def test_unknown_audit_codes_are_not_exposed_to_the_user():
    row = _audit_display(make_log(
        "unknown_internal_action",
        "unknown_internal_entity",
        '{"unknown_field": "internal_status_code"}',
    ))
    assert row["action"] == "Другое действие"
    assert row["entity"] == "Другой раздел"
    assert row["details"] == "Дополнительные сведения: Другое значение"
    assert "unknown" not in str(row).lower()
