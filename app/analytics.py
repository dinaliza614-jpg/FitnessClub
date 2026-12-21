"""Live analytics calculated from current database records."""
from datetime import date, timedelta

from sqlalchemy import func

from app import db
from app.models import Attendance, Booking, Client, Training


def build_analytics(date_from, date_to):
    training_rows = Training.query.filter(
        Training.training_date >= date_from,
        Training.training_date <= date_to,
    ).all()
    training_ids = [item.id for item in training_rows]
    bookings = Booking.query.filter(Booking.training_id.in_(training_ids)).all() if training_ids else []
    attendance_rows = Attendance.query.join(Booking).join(Training).filter(
        Training.training_date >= date_from,
        Training.training_date <= date_to,
    ).all()

    capacity = sum(item.capacity for item in training_rows)
    active_bookings = sum(item.status == "active" for item in bookings)
    attended = sum(item.status in {"present", "late"} for item in attendance_rows)
    absent = sum(item.status == "absent" for item in attendance_rows)
    distinct_clients = len({item.client_id for item in bookings})

    categories = {}
    for item in training_rows:
        categories[item.title] = categories.get(item.title, 0) + sum(
            booking.training_id == item.id for booking in bookings
        )
    category_rows = sorted(categories.items(), key=lambda pair: (-pair[1], pair[0]))[:8]

    status_counts = {"Присутствовал": 0, "Опоздал": 0, "Отсутствовал": 0}
    for item in attendance_rows:
        label = {"present": "Присутствовал", "late": "Опоздал", "absent": "Отсутствовал"}.get(item.status)
        if label:
            status_counts[label] += 1

    daily = {}
    for item in training_rows:
        key = item.training_date.strftime("%d.%m")
        daily[key] = daily.get(key, 0) + 1
    daily_rows = sorted(daily.items(), key=lambda pair: pair[0])

    return {
        "trainings_count": len(training_rows),
        "bookings_count": len(bookings),
        "active_bookings": active_bookings,
        "attended_count": attended,
        "absent_count": absent,
        "clients_count": distinct_clients,
        "capacity": capacity,
        "occupancy_percent": round((len(bookings) / capacity) * 100, 1) if capacity else 0,
        "category_rows": category_rows,
        "status_rows": list(status_counts.items()),
        "daily_rows": daily_rows,
    }
