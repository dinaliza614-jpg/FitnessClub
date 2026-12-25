"""Initialize the Render database and prepare its administrator and demo accounts.

Run as Render's startup preparation command:
    python scripts/render_init_db.py

Set INITIAL_ADMIN_USERNAME and INITIAL_ADMIN_PASSWORD in Render's environment
to create the first main administrator. Demo accounts are intentionally not created in the production database.
"""
import os
import sys
from sqlalchemy import inspect, text

# When this file is executed directly, Python puts the scripts/ directory on
# sys.path. Add the repository root so the sibling app/ package is importable.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Employee


def main():
    app = create_app()
    with app.app_context():
        db.create_all()
        columns = {column["name"] for column in inspect(db.engine).get_columns("employees")}
        if "email" not in columns:
            db.session.execute(text("ALTER TABLE employees ADD COLUMN email VARCHAR(254)"))
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_employees_email ON employees(email) WHERE email IS NOT NULL"))
        db.session.commit()
        username = os.getenv("INITIAL_ADMIN_USERNAME", "").strip()
        password = os.getenv("INITIAL_ADMIN_PASSWORD", "")

        if bool(username) != bool(password):
            raise RuntimeError(
                "Set both INITIAL_ADMIN_USERNAME and INITIAL_ADMIN_PASSWORD, or leave both empty."
            )

        if username and password:
            if len(username) < 3 or len(username) > 80:
                raise RuntimeError("INITIAL_ADMIN_USERNAME must contain 3 to 80 characters.")
            if len(password) < 12:
                raise RuntimeError("INITIAL_ADMIN_PASSWORD must contain at least 12 characters.")

            existing_admin = Employee.query.filter_by(role="main_admin").first()
            if existing_admin is None:
                if Employee.query.filter_by(username=username).first():
                    raise RuntimeError("The chosen initial administrator username already exists.")
                admin = Employee(
                    username=username,
                    password_hash=generate_password_hash(password),
                    role="main_admin",
                    is_active=True,
                )
                db.session.add(admin)
                db.session.commit()
                print("Initial main administrator created.")
            else:
                print("A main administrator already exists; no account changes made.")
        else:
            print("Database tables initialized. No initial administrator was configured.")



if __name__ == "__main__":
    main()
