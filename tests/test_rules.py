from datetime import date, time
from app.freezes import calculate_extended_end_date
from app.trainers import intervals_overlap
from app.trainings import available_places


def test_freeze_period_is_inclusive():
    assert calculate_extended_end_date(date(2026, 1, 31), date(2026, 2, 1), date(2026, 2, 3)) == date(2026, 2, 3)


def test_trainer_overlapping_intervals_are_detected():
    assert intervals_overlap(time(10, 0), time(11, 0), time(10, 30), time(11, 30))


def test_touching_trainer_intervals_do_not_overlap():
    assert not intervals_overlap(time(10, 0), time(11, 0), time(11, 0), time(12, 0))


def test_available_places_never_below_zero():
    assert available_places(10, 12) == 0
