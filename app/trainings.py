"""Training schedule and capacity helpers."""


def available_places(capacity, active_bookings):
    return max(0, capacity - active_bookings)
