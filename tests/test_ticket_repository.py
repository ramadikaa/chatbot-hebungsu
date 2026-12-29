
from app.database.repository import (
    create_customer,
    create_ticket,
    get_ticket_by_id,
    get_ticket_by_code,
    get_active_ticket,
    update_ticket_status,
    delete_customer,
)


def test_ticket_crud():
    customer = create_customer(
        phone_number="6281234567892",
        display_name="Ticket Tester",
    )

    customer_id = customer["id"]

    try:
        # CREATE
        ticket = create_ticket(
            customer_id=customer_id,
            summary="Pelanggan membutuhkan bantuan admin.",
        )

        ticket_id = ticket["id"]
        ticket_code = ticket["ticket_code"]

        assert ticket["status"] == "waiting_admin"
        assert ticket_code.startswith("T-")

        # READ BY ID
        result = get_ticket_by_id(ticket_id)

        assert result is not None
        assert result["id"] == ticket_id

        # READ BY CODE
        result = get_ticket_by_code(ticket_code)

        assert result is not None
        assert result["ticket_code"] == ticket_code

        # READ ACTIVE TICKET
        active = get_active_ticket(customer_id)

        assert active is not None
        assert active["id"] == ticket_id

        # REUSE ACTIVE TICKET
        second_ticket = create_ticket(
            customer_id=customer_id,
            summary="Permintaan bantuan kedua.",
        )

        assert second_ticket["id"] == ticket_id

        # UPDATE STATUS
        updated = update_ticket_status(
            ticket_id,
            status="in_progress",
            assigned_admin_phone="6281234567899",
        )

        assert updated["status"] == "in_progress"
        assert updated["assigned_admin_phone"] == "6281234567899"

        # CLOSE TICKET
        closed = update_ticket_status(
            ticket_id,
            status="closed",
        )

        assert closed["status"] == "closed"
        assert closed["closed_at"] is not None

        # NO ACTIVE TICKET
        assert get_active_ticket(customer_id) is None

    finally:
        delete_customer(customer_id)


def test_auto_close_stale_tickets():
    from datetime import datetime, timedelta, timezone
    from app.database.connection import get_connection
    from app.database.repository import auto_close_stale_tickets

    stale_customer = create_customer("6281234567991", "Stale Ticket User")
    fresh_customer = create_customer("6281234567992", "Fresh Ticket User")

    try:
        stale_ticket = create_ticket(stale_customer["id"], summary="Lupa ditutup")
        fresh_ticket = create_ticket(fresh_customer["id"], summary="Masih aktif")

        old_iso = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                """
                UPDATE admin_tickets
                SET created_at = ?, updated_at = ?, last_customer_message_at = ?
                WHERE id = ?
                """,
                (old_iso, old_iso, old_iso, stale_ticket["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        closed = auto_close_stale_tickets(max_idle_hours=12)
        closed_ids = {t["id"] for t in closed}

        assert stale_ticket["id"] in closed_ids
        assert fresh_ticket["id"] not in closed_ids
        assert get_ticket_by_id(stale_ticket["id"])["status"] == "closed"
        assert get_ticket_by_id(stale_ticket["id"])["closed_at"] is not None
        assert get_active_ticket(stale_customer["id"]) is None
        assert get_active_ticket(fresh_customer["id"]) is not None
    finally:
        delete_customer(stale_customer["id"])
        delete_customer(fresh_customer["id"])
