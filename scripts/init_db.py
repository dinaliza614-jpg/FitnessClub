from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text
from app import create_app, db

def main():
    app = create_app()
    with app.app_context():
        db.create_all()
        inspector = inspect(db.engine)
        if "employees" in inspector.get_table_names():
            columns = {column["name"] for column in inspector.get_columns("employees")}
            if "role" not in columns:
                db.session.execute(text("ALTER TABLE employees ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'visitor'"))
                db.session.commit()
        print("База данных и таблицы успешно созданы. Существующие данные сохранены.")

if __name__ == "__main__":
    main()
