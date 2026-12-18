"""Attendance rules. An employee records attendance after the training."""


def mark_attendance(booking, status):
    if status not in {"present", "absent", "late"}:
        raise ValueError("Недопустимый статус посещения.")
    booking.status = "attended" if status in {"present", "late"} else "missed"
