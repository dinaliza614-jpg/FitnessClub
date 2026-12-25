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
        columns = {column["name"] for column in inspect(db.engine).get_columns("employees")}
        if "client_id" not in columns:
            db.session.execute(text("ALTER TABLE employees ADD COLUMN client_id INTEGER REFERENCES clients(id)"))
        if "trainer_id" not in columns:
            db.session.execute(text("ALTER TABLE employees ADD COLUMN trainer_id INTEGER REFERENCES trainers(id)"))
        if "email" not in columns:
            db.session.execute(text("ALTER TABLE employees ADD COLUMN email VARCHAR(254)"))
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_employees_email ON employees(email) WHERE email IS NOT NULL"))
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_employees_client_id ON employees(client_id) WHERE client_id IS NOT NULL"))
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_employees_trainer_id ON employees(trainer_id) WHERE trainer_id IS NOT NULL"))
        db.session.commit()
        print("База данных и таблицы успешно созданы. Существующие данные сохранены.")

if __name__ == "__main__":
    main()
