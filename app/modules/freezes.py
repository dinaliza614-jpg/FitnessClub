"""Subscription freeze validation and date extension rules."""
from datetime import date, timedelta

from app import db
from app.models import SubscriptionFreeze


def calculate_extended_end_date(current_end_date, freeze_start, freeze_end):
    if freeze_end < freeze_start:
        raise ValueError("Дата окончания заморозки не может быть раньше даты начала.")
    frozen_days = (freeze_end - freeze_start).days + 1
    return current_end_date + timedelta(days=frozen_days)


def create_subscription_freeze(subscription, freeze_start, freeze_end):
    if subscription.status != "active":
        raise ValueError("Заморозить можно только действующий абонемент.")
    if freeze_end < freeze_start:
        raise ValueError("Дата окончания заморозки не может быть раньше даты начала.")
    if freeze_start < subscription.start_date or freeze_end > subscription.end_date:
        raise ValueError("Период заморозки должен находиться внутри срока абонемента.")

    existing = SubscriptionFreeze.query.filter(
        SubscriptionFreeze.subscription_id == subscription.id,
        SubscriptionFreeze.status != "cancelled",
        SubscriptionFreeze.start_date <= freeze_end,
        SubscriptionFreeze.end_date >= freeze_start,
    ).first()
    if existing:
        raise ValueError("Период заморозки пересекается с уже оформленной заморозкой.")

    old_end_date = subscription.end_date
    subscription.end_date = calculate_extended_end_date(old_end_date, freeze_start, freeze_end)
    freeze = SubscriptionFreeze(
        subscription_id=subscription.id,
        start_date=freeze_start,
        end_date=freeze_end,
        status="completed" if freeze_end < date.today() else "active",
    )
    db.session.add(freeze)
    db.session.commit()
    return freeze
