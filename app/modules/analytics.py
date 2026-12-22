"""Live analytics calculated from current database records."""
from app.models import Attendance, Booking, Training


def build_analytics(date_from, date_to):
    """Calculate report metrics and chart series from the selected date range."""
    training_rows = Training.query.filter(
        Training.training_date >= date_from,
        Training.training_date <= date_to,
    ).order_by(Training.training_date, Training.start_time, Training.id).all()
    training_ids = [item.id for item in training_rows]
    bookings = (
        Booking.query.filter(Booking.training_id.in_(training_ids)).all()
        if training_ids else []
    )
    attendance_rows = Attendance.query.join(Booking).join(Training).filter(
        Training.training_date >= date_from,
        Training.training_date <= date_to,
    ).all()

    capacity = sum(item.capacity for item in training_rows)
    active_bookings = sum(item.status == "active" for item in bookings)
    counted_bookings = [item for item in bookings if item.status != "cancelled"]
    attended = sum(item.status in {"present", "late"} for item in attendance_rows)
    absent = sum(item.status == "absent" for item in attendance_rows)
    distinct_clients = len({item.client_id for item in counted_bookings})

    categories = {}
    trainer_load = {}
    for item in training_rows:
        booking_count = sum(
            booking.training_id == item.id and booking.status != "cancelled"
            for booking in bookings
        )
        categories[item.title] = categories.get(item.title, 0) + booking_count
        trainer_name = item.trainer.full_name
        current = trainer_load.setdefault(trainer_name, {"trainings": 0, "bookings": 0})
        current["trainings"] += 1
        current["bookings"] += booking_count

    category_rows = sorted(categories.items(), key=lambda pair: (-pair[1], pair[0]))[:8]
    trainer_rows = sorted(
        ((name, values["trainings"], values["bookings"]) for name, values in trainer_load.items()),
        key=lambda row: (-row[1], row[0]),
    )

    status_counts = {"Присутствовал": 0, "Опоздал": 0, "Отсутствовал": 0}
    for item in attendance_rows:
        label = {"present": "Присутствовал", "late": "Опоздал", "absent": "Отсутствовал"}.get(item.status)
        if label:
            status_counts[label] += 1

    daily = {}
    for item in training_rows:
        daily[item.training_date] = daily.get(item.training_date, 0) + 1
    daily_rows = [(day.strftime("%d.%m"), daily[day]) for day in sorted(daily)]

    return {
        "trainings_count": len(training_rows),
        "bookings_count": len(bookings),
        "active_bookings": active_bookings,
        "occupied_bookings": len(counted_bookings),
        "cancelled_bookings": len(bookings) - len(counted_bookings),
        "attended_count": attended,
        "absent_count": absent,
        "clients_count": distinct_clients,
        "capacity": capacity,
        "occupancy_percent": round((len(counted_bookings) / capacity) * 100, 1) if capacity else 0,
        "category_rows": category_rows,
        "trainer_rows": trainer_rows,
        "status_rows": list(status_counts.items()),
        "daily_rows": daily_rows,
    }
