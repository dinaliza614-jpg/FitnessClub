"""Booking rules.

In PostgreSQL, lock the selected Training row with SELECT FOR UPDATE inside
one transaction before checking capacity and inserting a booking. This serializes
simultaneous booking attempts for the same training.
"""


def validate_booking(client, subscription, training, active_bookings):
    if client is None:
        raise ValueError("Клиент не найден.")
    if subscription is None or subscription.client_id != client.id:
        raise ValueError("Выберите абонемент этого клиента.")
    if subscription.status != "active":
        raise ValueError("Абонемент не действует.")
    if active_bookings >= training.capacity:
        raise ValueError("Свободных мест нет.")
