"""Booking validation rules shared by HTTP handlers and tests."""


def validate_booking(client, subscription, training, active_bookings, today=None):
    if client is None:
        raise ValueError("Клиент не найден.")
    if subscription is None or subscription.client_id != client.id:
        raise ValueError("Выберите абонемент этого клиента.")
    if training is None:
        raise ValueError("Тренировка не найдена.")
    if subscription.status != "active":
        raise ValueError("Абонемент не действует.")
    if not (subscription.start_date <= training.training_date <= subscription.end_date):
        raise ValueError("Дата тренировки не входит в срок абонемента.")
    if subscription.visit_limit is not None and subscription.visits_used >= subscription.visit_limit:
        raise ValueError("Лимит посещений абонемента исчерпан.")
    for freeze in getattr(subscription, "freezes", ()):
        if freeze.status != "cancelled" and freeze.start_date <= training.training_date <= freeze.end_date:
            raise ValueError("На дату тренировки абонемент находится на заморозке.")
    if active_bookings >= training.capacity:
        raise ValueError("Свободных мест нет.")
    return True
