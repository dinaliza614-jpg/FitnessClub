"""Attendance state and subscription-visit counter rules."""


COUNTED_STATUSES = {"present", "late"}


def mark_attendance(booking, status):
    if status not in {"present", "absent", "late"}:
        raise ValueError("Выберите один из предложенных вариантов посещения.")
    booking.status = "attended" if status in COUNTED_STATUSES else "missed"


def visit_counter_delta(previous_status, new_status):
    was_counted = previous_status in COUNTED_STATUSES
    is_counted = new_status in COUNTED_STATUSES
    return int(is_counted) - int(was_counted)
