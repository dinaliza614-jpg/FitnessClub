"""Persistent audit trail for significant application operations."""
import json
from datetime import datetime

from app import db
from app.models import ActionLog


def record_action(action, entity_type, entity_id=None, result="success",
                  old_values=None, new_values=None, actor="Локальный пользователь"):
    entry = ActionLog(
        occurred_at=datetime.utcnow(),
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        result=result,
        actor=actor,
        old_values=json.dumps(old_values, ensure_ascii=False, default=str) if old_values is not None else None,
        new_values=json.dumps(new_values, ensure_ascii=False, default=str) if new_values is not None else None,
    )
    db.session.add(entry)
    return entry
