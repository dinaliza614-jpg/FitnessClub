"""Subscription rules for the simplified MVP."""


def subscription_is_valid(subscription, today):
    return (subscription.status == "active" and subscription.start_date <= today <= subscription.end_date and (subscription.visit_limit is None or subscription.visits_used < subscription.visit_limit))


def can_visit_training(subscription, training):
    # MVP: every active subscription grants access to every training.
    return subscription.status == "active"
