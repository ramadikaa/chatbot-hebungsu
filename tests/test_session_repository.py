
import json
import pytest

from app.database.repository import (
    create_customer,
    create_session,
    get_active_session,
    get_session_by_id,
    update_session_activity,
    expire_session,
    delete_customer,
)


def test_session_crud():
    customer = create_customer(
        phone_number="6281234567891",
        display_name="Session Tester",
    )

    customer_id = customer["id"]
    session_id = None

    try:
        # CREATE
        session = create_session(
            customer_id=customer_id,
            timeout_minutes=30,
            current_intent="package_info",
            flow_state="package_selection",
            context={"last_package_id": "PKG-001"},
        )

        session_id = session["id"]

        assert session["status"] == "active"
        assert session["current_intent"] == "package_info"
        assert session["flow_state"] == "package_selection"

        context = json.loads(session["context_json"])
        assert context["last_package_id"] == "PKG-001"

        # READ BY ID
        result = get_session_by_id(session_id)

        assert result is not None
        assert result["id"] == session_id

        # READ ACTIVE SESSION
        active = get_active_session(customer_id)

        assert active is not None
        assert active["id"] == session_id

        # CHECK ONE ACTIVE SESSION RULE
        with pytest.raises(ValueError):
            create_session(customer_id=customer_id)

        # UPDATE ACTIVITY
        updated = update_session_activity(
            session_id,
            timeout_minutes=30,
        )

        assert updated is not None
        assert updated["expires_at"] > updated["last_activity_at"]

        # EXPIRE SESSION
        expired = expire_session(session_id)

        assert expired is True

        result = get_session_by_id(session_id)

        assert result["status"] == "expired"
        assert result["ended_at"] is not None

        # NO ACTIVE SESSION
        assert get_active_session(customer_id) is None

    finally:
        # Customer deletion cascades to its sessions.
        delete_customer(customer_id)
