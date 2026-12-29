
from app.database.repository import (
    create_customer,
    create_message,
    register_processed_message,
    get_processed_message,
    update_processed_message_status,
    delete_customer,
)
import uuid


def test_processed_message_repository():
    customer = create_customer(
        phone_number="6281234567894",
        display_name="Webhook Tester",
    )

    customer_id = customer["id"]
    unique_id = uuid.uuid4().hex

    try:
        message = create_message(
            customer_id=customer_id,
            direction="inbound",
            sender_type="customer",
            sender_phone="6281234567894",
            content="Halo chatbot",
        )

        # REGISTER EVENT
        event = register_processed_message(
            event_fingerprint=f"fingerprint-{unique_id}",
            provider_event_id=f"provider-event-{unique_id}",
            message_id=message["id"],
        )

        assert event["is_duplicate"] is False
        assert event["processing_status"] == "received"

        event_id = event["id"]

        # DUPLICATE EVENT
        duplicate = register_processed_message(
            event_fingerprint=f"fingerprint-{unique_id}",
            provider_event_id=f"provider-event-{unique_id}",
            message_id=message["id"],
        )

        assert duplicate["is_duplicate"] is True
        assert duplicate["id"] == event_id

        # READ EVENT
        result = get_processed_message(event_id)

        assert result is not None
        assert result["event_fingerprint"] == f"fingerprint-{unique_id}"

        # UPDATE STATUS
        updated = update_processed_message_status(
            event_id,
            status="processed",
        )

        assert updated["processing_status"] == "processed"
        assert updated["processed_at"] is not None

        # INVALID STATUS
        try:
            update_processed_message_status(
                event_id,
                status="unknown",
            )
            assert False, "Seharusnya ValueError"
        except ValueError:
            pass

    finally:
        delete_customer(customer_id)
