"""Business operations and schedule validation for trainers."""
from datetime import datetime, timedelta

from sqlalchemy import or_

from app import db
from app.models import Trainer, Training


def intervals_overlap(first_start, first_end, second_start, second_end):
    return first_start < second_end and first_end > second_start


def validate_trainer_schedule(new_start, new_end, existing_intervals):
    if new_start >= new_end:
        raise ValueError("Время окончания должно быть позже времени начала.")
    for existing_start, existing_end in existing_intervals:
        if intervals_overlap(new_start, new_end, existing_start, existing_end):
            raise ValueError("У тренера уже есть занятие в это время.")


def validate_trainer_data(full_name, specialization=None):
    full_name = (full_name or "").strip()
    specialization = (specialization or "").strip() or None
    if len(full_name) < 2 or len(full_name) > 150:
        raise ValueError("ФИО тренера должно содержать от 2 до 150 символов.")
    if specialization and len(specialization) > 100:
        raise ValueError("Специализация не должна превышать 100 символов.")
    return full_name, specialization


def search_trainers(query=""):
    statement = Trainer.query
    query = (query or "").strip()
    if query:
        pattern = f"%{query}%"
        statement = statement.filter(
            or_(Trainer.full_name.ilike(pattern), Trainer.specialization.ilike(pattern))
        )
    return statement.order_by(Trainer.full_name).all()


def create_trainer(full_name, specialization=None):
    full_name, specialization = validate_trainer_data(full_name, specialization)
    trainer = Trainer(full_name=full_name, specialization=specialization)
    db.session.add(trainer)
    db.session.commit()
    return trainer


def update_trainer(trainer, full_name, specialization=None):
    full_name, specialization = validate_trainer_data(full_name, specialization)
    trainer.full_name = full_name
    trainer.specialization = specialization
    db.session.commit()
    return trainer


def ensure_trainer_available(trainer_id, training_date, start_time, duration_minutes, exclude_training_id=None):
    """Reject a training that overlaps another training assigned to the same trainer."""
    new_start = datetime.combine(training_date, start_time)
    new_end = new_start + timedelta(minutes=duration_minutes)

    statement = Training.query.filter_by(trainer_id=trainer_id)
    if exclude_training_id is not None:
        statement = statement.filter(Training.id != exclude_training_id)

    for existing in statement.all():
        existing_start = datetime.combine(existing.training_date, existing.start_time)
        existing_end = existing_start + timedelta(minutes=existing.duration_minutes)
        if intervals_overlap(new_start, new_end, existing_start, existing_end):
            raise ValueError("У тренера уже есть занятие в это время.")
