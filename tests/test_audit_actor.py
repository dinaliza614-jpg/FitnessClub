from app import db
from app.models import ActionLog


def test_audit_log_records_authenticated_actor(client, app):
    response = client.post(
        "/clients",
        data={
            "full_name": "Автор Журнала",
            "phone": "+79990008881",
            "email": "audit-actor@example.com",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        entry = ActionLog.query.filter_by(action="create", entity_type="client").order_by(ActionLog.id.desc()).first()
        assert entry is not None
        assert entry.actor == "fixture-admin"
