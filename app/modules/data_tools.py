"""CSV import, bulk booking operations and safe SQLite backups."""
import csv
import io
import sqlite3
from datetime import datetime
from pathlib import Path

from app import db
from app.models import ActionLog, Attendance, Booking, Client

CLIENT_COLUMNS = {"full_name", "phone", "email"}
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 500


def preview_clients_csv(raw: bytes):
    if not raw or len(raw) > MAX_IMPORT_BYTES:
        raise ValueError("Файл пустой или превышает ограничение 2 МБ.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Не удалось прочитать файл. В Excel выберите «Сохранить как» и сохраните таблицу в текстовом формате с разделителями.") from error
    try:
        reader = csv.DictReader(io.StringIO(text))
        aliases = {
            "full_name": {"full_name", "фио", "имя и фамилия"},
            "phone": {"phone", "телефон"},
            "email": {"email", "электронная почта"},
        }
        source_columns = {}
        for column in reader.fieldnames or []:
            normalized = column.strip().casefold()
            for field, names in aliases.items():
                if normalized in names:
                    source_columns[field] = column
        if set(source_columns) != CLIENT_COLUMNS:
            raise ValueError("В первой строке таблицы укажите три столбца: «ФИО», «Телефон» и «Электронная почта».")
        rows, seen_phones, seen_emails = [], set(), set()
        for line, item in enumerate(reader, start=2):
            if line > MAX_IMPORT_ROWS + 1:
                raise ValueError(f"Можно загрузить не более {MAX_IMPORT_ROWS} клиентов за один раз.")
            row = {key: (item.get(source_columns[key]) or "").strip() for key in CLIENT_COLUMNS}
            reason = None
            if not row["full_name"] or len(row["full_name"]) > 150:
                reason = "Не заполнено ФИО или превышено 150 символов."
            elif not row["phone"] or len(row["phone"]) > 20:
                reason = "Не заполнен телефон или превышено 20 символов."
            elif row["email"] and ("@" not in row["email"] or len(row["email"]) > 254):
                reason = "Неверно указана электронная почта."
            elif row["phone"] in seen_phones:
                reason = "Дубликат телефона внутри файла."
            elif row["email"] and row["email"] in seen_emails:
                reason = "Эта электронная почта повторяется в файле."
            else:
                seen_phones.add(row["phone"])
                if row["email"]:
                    seen_emails.add(row["email"])
                if Client.query.filter_by(phone=row["phone"]).first():
                    reason = "Клиент с таким телефоном уже существует."
                elif row["email"] and Client.query.filter_by(email=row["email"]).first():
                    reason = "Клиент с такой электронной почтой уже есть в клубе."
            rows.append({"line": line, **row, "valid": reason is None, "error": reason})
        if not rows:
            raise ValueError("В файле нет строк для импорта.")
        return rows
    except csv.Error as error:
        raise ValueError("Не удалось прочитать таблицу. Проверьте, что значения в ней разделены правильно и все кавычки закрыты.") from error


def import_clients(rows, actor="Система"):
    created, rejected = 0, []
    try:
        for row in rows:
            if not row.get("valid"):
                rejected.append({"line": row.get("line"), "error": row.get("error") or "Строка не прошла проверку."})
                continue
            if Client.query.filter_by(phone=row["phone"]).first():
                rejected.append({"line": row.get("line"), "error": "Телефон уже используется."})
                continue
            if row.get("email") and Client.query.filter_by(email=row["email"]).first():
                rejected.append({"line": row.get("line"), "error": "Электронная почта уже используется."})
                continue
            db.session.add(Client(full_name=row["full_name"], phone=row["phone"], email=row.get("email") or None))
            db.session.flush()
            created += 1
        db.session.add(ActionLog(action="import", entity_type="client", entity_id=None,
            result="success" if not rejected else "partial", actor=actor,
            new_values=f'{{"created": {created}, "rejected": {len(rejected)}}}'))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return created, rejected


def bulk_update_bookings(booking_ids, operation, actor_id, actor_name="Система"):
    ids = sorted({int(value) for value in booking_ids})
    if not ids:
        raise ValueError("Выберите хотя бы одну запись.")
    if len(ids) > 200:
        raise ValueError("За одну операцию можно обработать не более 200 записей.")
    if operation not in {"cancel", "present", "absent"}:
        raise ValueError("Не удалось определить выбранное действие. Обновите страницу и попробуйте ещё раз.")
    records = Booking.query.filter(Booking.id.in_(ids)).with_for_update().all()
    found = {record.id for record in records}
    results = []
    try:
        for booking in records:
            if operation == "cancel":
                if booking.status != "active":
                    results.append((booking.id, False, "Запись не активна."))
                    continue
                booking.status = "cancelled"
            else:
                if booking.status == "cancelled":
                    results.append((booking.id, False, "Нельзя отметить отменённую запись."))
                    continue
                status = "present" if operation == "present" else "absent"
                old = booking.attendance.status if booking.attendance else None
                from app.modules.attendance import visit_counter_delta
                delta = visit_counter_delta(old, status)
                if delta > 0 and booking.subscription.visit_limit is not None and booking.subscription.visits_used >= booking.subscription.visit_limit:
                    results.append((booking.id, False, "Исчерпан лимит посещений абонемента."))
                    continue
                if booking.attendance:
                    booking.attendance.status = status
                else:
                    db.session.add(Attendance(booking_id=booking.id, status=status, recorded_by=actor_id))
                booking.subscription.visits_used = max(0, booking.subscription.visits_used + delta)
                booking.status = "attended" if status == "present" else "missed"
            results.append((booking.id, True, "Выполнено."))
        for booking_id in sorted(set(ids) - found):
            results.append((booking_id, False, "Запись не найдена."))
        db.session.add(ActionLog(action="bulk_" + operation, entity_type="booking", entity_id=None,
            result="success" if all(item[1] for item in results) else "partial",
            actor=actor_name, new_values=str(results)))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return results


def _database_path():
    database = db.engine.url.database
    if not database or database == ":memory:":
        raise ValueError("Создание резервной копии сейчас доступно только для локальной базы приложения.")
    return Path(database).resolve()


def create_backup(backup_dir=None):
    source = _database_path()
    if not source.exists():
        raise FileNotFoundError("Файл базы данных ещё не создан.")
    destination_dir = Path(backup_dir) if backup_dir else source.parent / "backups"
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / f"fitnessclub_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.sqlite3"
    db.session.flush()
    try:
        with sqlite3.connect(source) as source_connection, sqlite3.connect(destination) as target_connection:
            source_connection.backup(target_connection)
            if target_connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Созданная копия не прошла проверку. Попробуйте создать её ещё раз.")
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


def list_backups(backup_dir=None):
    source = _database_path()
    directory = Path(backup_dir) if backup_dir else source.parent / "backups"
    return sorted((path for path in directory.glob("fitnessclub_*.sqlite3") if path.is_file()), reverse=True) if directory.exists() else []


def restore_backup(backup_path):
    source = _database_path()
    selected = Path(backup_path).resolve()
    allowed = (source.parent / "backups").resolve()
    if selected.parent != allowed or not selected.is_file():
        raise ValueError("Выбранный файл резервной копии недоступен.")
    with sqlite3.connect(selected) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {"clients", "employees", "trainers", "subscriptions", "trainings", "bookings"}
    if integrity != "ok" or not required.issubset(tables):
        raise ValueError("Выбранный файл не похож на резервную копию FitnessClub.")
    create_backup()
    db.session.remove()
    db.engine.dispose()
    temporary = source.with_suffix(".restore.tmp")
    try:
        with sqlite3.connect(selected) as src, sqlite3.connect(temporary) as dst:
            src.backup(dst)
        temporary.replace(source)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return source
