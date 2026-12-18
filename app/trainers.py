"""Trainer schedule validation."""


def intervals_overlap(first_start, first_end, second_start, second_end):
    return first_start < second_end and first_end > second_start


def validate_trainer_schedule(new_start, new_end, existing_intervals):
    for existing_start, existing_end in existing_intervals:
        if intervals_overlap(new_start, new_end, existing_start, existing_end):
            raise ValueError("У тренера уже есть занятие в это время.")
