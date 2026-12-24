from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from getpass import getpass
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import Employee

def main():
    app = create_app()
    with app.app_context():
        db.create_all()
        if Employee.query.filter_by(role="main_admin").first():
            print("Главный администратор уже создан. Новая учётная запись не добавлена.")
            return
        username = input("Логин главного администратора: ").strip()
        password = getpass("Пароль (не менее 8 символов): ")
        confirm = getpass("Повторите пароль: ")
        if len(username) < 3 or len(password) < 8:
            print("Логин должен содержать минимум 3 символа, пароль — минимум 8.")
            return
        if password != confirm:
            print("Пароли не совпадают.")
            return
        if Employee.query.filter_by(username=username).first():
            print("Такой логин уже существует.")
            return
        db.session.add(Employee(username=username, password_hash=generate_password_hash(password), role="main_admin"))
        db.session.commit()
        print("Главный администратор создан. Запустите приложение и войдите в систему.")

if __name__ == "__main__":
    main()
