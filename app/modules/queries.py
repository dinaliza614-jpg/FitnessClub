"""Reusable database query for the training list and its CSV export."""
from datetime import date

from sqlalchemy import or_

from app.models import Trainer, Training


SORTS = {
    "date_asc": (Training.training_date.asc(), Training.start_time.asc(), Training.id.asc()),
    "date_desc": (Training.training_date.desc(), Training.start_time.desc(), Training.id.desc()),
    "title_asc": (Training.title.asc(), Training.id.asc()),
    "title_desc": (Training.title.desc(), Training.id.desc()),
    "capacity_asc": (Training.capacity.asc(), Training.id.asc()),
    "capacity_desc": (Training.capacity.desc(), Training.id.desc()),
}


def training_query(args):
    statement = Training.query.join(Training.trainer)
    search = (args.get("q") or "").strip()
    if search:
        # SQLite's built-in lower() is ASCII-only; include common Unicode case variants.
        variants = {search, search.lower(), search.upper(), search[:1].upper() + search[1:]}
        conditions = []
        for value in variants:
            pattern = f"%{value}%"
            conditions.extend([
                Training.title.like(pattern),
                Trainer.full_name.like(pattern),
                Trainer.specialization.like(pattern),
            ])
        statement = statement.filter(or_(*conditions))

    trainer_id = (args.get("trainer_id") or "").strip()
    if trainer_id:
        if not trainer_id.isdigit():
            raise ValueError("Выберите тренера из списка.")
        statement = statement.filter(Training.trainer_id == int(trainer_id))

    date_from = (args.get("date_from") or "").strip()
    date_to = (args.get("date_to") or "").strip()
    try:
        if date_from:
            statement = statement.filter(Training.training_date >= date.fromisoformat(date_from))
        if date_to:
            statement = statement.filter(Training.training_date <= date.fromisoformat(date_to))
    except ValueError as error:
        raise ValueError("Укажите корректные даты начала и окончания периода.") from error
    if date_from and date_to and date_from > date_to:
        raise ValueError("Начальная дата не может быть позже конечной.")

    capacity_min = (args.get("capacity_min") or "").strip()
    if capacity_min:
        if not capacity_min.isdigit():
            raise ValueError("Минимальная вместимость должна быть целым числом.")
        statement = statement.filter(Training.capacity >= int(capacity_min))

    sort = args.get("sort", "date_asc")
    if sort not in SORTS:
        sort = "date_asc"
    return statement.order_by(*SORTS[sort]), sort
