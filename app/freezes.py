"""Subscription-freeze date calculations."""
from datetime import timedelta


def calculate_extended_end_date(current_end_date, freeze_start, freeze_end):
    if freeze_end < freeze_start:
        raise ValueError("Дата окончания заморозки не может быть раньше даты начала.")
    frozen_days = (freeze_end - freeze_start).days + 1
    return current_end_date + timedelta(days=frozen_days)
