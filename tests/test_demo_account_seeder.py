from werkzeug.security import check_password_hash

from app.models import Employee
from scripts.demo_accounts import DEMO_ACCOUNTS, seed_demo_accounts


def test_demo_account_seeder_writes_all_roles_and_valid_password_hashes(app):
    seed_demo_accounts(app)

    with app.app_context():
        for account in DEMO_ACCOUNTS:
            user = Employee.query.filter_by(username=account["username"]).one()
            assert user.is_active is True
            assert user.role == account["role"]
            assert check_password_hash(user.password_hash, account["password"])

        assert Employee.query.filter(
            Employee.username.in_([item["username"] for item in DEMO_ACCOUNTS])
        ).count() == 4


def test_demo_account_seeder_is_repeatable_without_duplicate_users(app):
    seed_demo_accounts(app)
    seed_demo_accounts(app)

    with app.app_context():
        for account in DEMO_ACCOUNTS:
            assert Employee.query.filter_by(username=account["username"]).count() == 1
