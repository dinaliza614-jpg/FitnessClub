from datetime import date
from types import SimpleNamespace

import pytest

from app.modules.attendance import mark_attendance, visit_counter_delta
from app.modules.bookings import validate_booking


def make_booking_context():
    client = SimpleNamespace(id=1)
    subscription = SimpleNamespace(
        client_id=1,
        status="active",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        visit_limit=10,
        visits_used=2,
    )
    training = SimpleNamespace(training_date=date(2026, 6, 1), capacity=8)
    return client, subscription, training


def test_booking_validation_accepts_valid_client_subscription_and_capacity():
    client, subscription, training = make_booking_context()
    assert validate_booking(client, subscription, training, active_bookings=7) is True


@pytest.mark.parametrize(
    "change, message",
    [
        ({"subscription_client_id": 2}, "абонемент этого клиента"),
        ({"subscription_status": "frozen"}, "Абонемент не действует"),
        ({"training_date": date(2027, 1, 1)}, "не входит в срок"),
        ({"visits_used": 10}, "Лимит посещений"),
        ({"active_bookings": 8}, "Свободных мест"),
    ],
)
def test_booking_validation_rejects_invalid_business_conditions(change, message):
    client, subscription, training = make_booking_context()
    active_bookings = change.get("active_bookings", 0)
    if "subscription_client_id" in change:
        subscription.client_id = change["subscription_client_id"]
    if "subscription_status" in change:
        subscription.status = change["subscription_status"]
    if "training_date" in change:
        training.training_date = change["training_date"]
    if "visits_used" in change:
        subscription.visits_used = change["visits_used"]
    with pytest.raises(ValueError, match=message):
        validate_booking(client, subscription, training, active_bookings)


def test_attendance_counter_changes_only_when_counted_state_changes():
    assert visit_counter_delta(None, "present") == 1
    assert visit_counter_delta("present", "late") == 0
    assert visit_counter_delta("late", "absent") == -1
    assert visit_counter_delta("absent", "absent") == 0


def test_attendance_service_updates_booking_state_and_rejects_unknown_status():
    booking = SimpleNamespace(status="active")
    mark_attendance(booking, "late")
    assert booking.status == "attended"
    mark_attendance(booking, "absent")
    assert booking.status == "missed"
    with pytest.raises(ValueError):
        mark_attendance(booking, "unknown")
