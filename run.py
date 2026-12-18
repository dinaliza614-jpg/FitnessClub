from app import create_app, db
from app.models import Employee
from werkzeug.security import generate_password_hash

app = create_app()

with app.app_context():
    db.create_all()
    if not Employee.query.filter_by(username="admin").first():
        db.session.add(Employee(
            username="admin",
            password_hash=generate_password_hash("admin12345"),
            is_active=True,
        ))
        db.session.commit()

if __name__ == "__main__":
    app.run(debug=True)
