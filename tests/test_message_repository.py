
from app.database.repository import (
    create_customer,
    create_session,
    create_ticket,
    create_message,
    get_message_by_id,
    get_messages_by_customer,
    get_messages_by_ticket,
    update_message_status,
    delete_customer,
)


def test_message_crud():
    customer = create_customer(
        phone_number="6281234567893",
        display_name="Message Tester",
    )

    customer_id = customer["id"]

    try:
        session = create_session(customer_id=customer_id)
        ticket = create_ticket(
            customer_id=customer_id,
            originating_session_id=session["id"],
            summary="Testing message repository",
        )

        # CREATE INBOUND MESSAGE
        message = create_message(
            customer_id=customer_id,
            session_id=session["id"],
            ticket_id=ticket["id"],
            direction="inbound",
            sender_type="customer",
            sender_phone="6281234567893",
            message_type="text",
            content="Halo, saya ingin bertanya.",
        )

        message_id = message["id"]

        assert message["direction"] == "inbound"
        assert message["sender_type"] == "customer"
        assert message["status"] == "received"

        # CREATE OUTBOUND MESSAGE
        reply = create_message(
            customer_id=customer_id,
            session_id=session["id"],
            direction="outbound",
            sender_type="bot",
            recipient_phone="6281234567893",
            message_type="text",
            content="Halo! Ada yang bisa kami bantu?",
            status="sent",
        )

        assert reply["direction"] == "outbound"
        assert reply["sender_type"] == "bot"
        assert reply["sent_at"] is not None

        # READ BY ID
        result = get_message_by_id(message_id)

        assert result is not None
        assert result["content"] == "Halo, saya ingin bertanya."

        # READ BY CUSTOMER
        customer_messages = get_messages_by_customer(customer_id)

        assert len(customer_messages) == 2

        # READ BY TICKET
        ticket_messages = get_messages_by_ticket(ticket["id"])

        assert len(ticket_messages) == 1
        assert ticket_messages[0]["id"] == message_id

        # UPDATE STATUS
        updated = update_message_status(
            message_id,
            status="processed",
        )

        assert updated["status"] == "processed"

        # UPDATE ERROR STATUS
        failed = update_message_status(
            message_id,
            status="failed",
            error_detail="Simulasi kegagalan pengiriman.",
        )

        assert failed["status"] == "failed"
        assert failed["error_detail"] == (
            "Simulasi kegagalan pengiriman."
        )

    finally:
        delete_customer(customer_id)
