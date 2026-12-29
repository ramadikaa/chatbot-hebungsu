
import uuid
from datetime import datetime, timedelta, timezone

from app.database.connection import get_connection
from app.database.repository import (
    create_customer,
    create_session,
    create_message,
    register_processed_message,
    get_message_by_id,
    get_processed_message,
    get_session_by_id,
    delete_customer,
)
from app.database.retention import cleanup_old_data


def test_database_retention():
    unique_id = uuid.uuid4().hex

    customer = create_customer(
        phone_number="6281234567897",
        display_name="Retention Tester",
    )

    customer_id = customer["id"]

    try:
        session = create_session(
            customer_id=customer_id,
            timeout_minutes=30,
        )

        old_message = create_message(
            customer_id=customer_id,
            session_id=session["id"],
            direction="inbound",
            sender_type="customer",
            content="Pesan lama",
        )

        recent_message = create_message(
            customer_id=customer_id,
            session_id=session["id"],
            direction="inbound",
            sender_type="customer",
            content="Pesan terbaru",
        )

        event = register_processed_message(
            event_fingerprint=f"retention-{unique_id}",
            provider_event_id=f"retention-event-{unique_id}",
            message_id=old_message["id"],
        )

        # Simulasikan data lama dan sesi yang kedaluwarsa.
        old_timestamp = (
            datetime.now(timezone.utc) - timedelta(days=31)
        ).isoformat()

        expired_timestamp = (
            datetime.now(timezone.utc) - timedelta(minutes=1)
        ).isoformat()

        connection = get_connection()

        try:
            connection.execute(
                """
                UPDATE messages
                SET created_at = ?
                WHERE id = ?
                """,
                (old_timestamp, old_message["id"]),
            )

            connection.execute(
                """
                UPDATE processed_messages
                SET received_at = ?
                WHERE id = ?
                """,
                (old_timestamp, event["id"]),
            )

            connection.execute(
                """
                UPDATE sessions
                SET expires_at = ?
                WHERE id = ?
                """,
                (expired_timestamp, session["id"]),
            )

            connection.commit()

        finally:
            connection.close()

        # JALANKAN RETENSI
        result = cleanup_old_data(retention_days=30)

        assert result["expired_sessions"] >= 1
        assert result["deleted_processed_messages"] >= 1
        assert result["deleted_messages"] >= 1

        # PESAN LAMA SUDAH DIHAPUS
        assert get_message_by_id(old_message["id"]) is None

        # EVENT LAMA SUDAH DIHAPUS
        assert get_processed_message(event["id"]) is None

        # PESAN TERBARU TETAP ADA
        assert get_message_by_id(recent_message["id"]) is not None

        # SESI KEDALUWARSA DITANDAI EXPIRED
        updated_session = get_session_by_id(session["id"])
        assert updated_session["status"] == "expired"

    finally:
        delete_customer(customer_id)


def test_retention_preserves_products_orders_and_promos():
    unique_id = uuid.uuid4().hex[:6].upper()
    old_timestamp = (
        datetime.now(timezone.utc) - timedelta(days=45)
    ).isoformat()

    customer = create_customer(
        phone_number="6281234567898",
        display_name="Retention Business Tester",
    )
    customer_id = customer["id"]
    product_code = f"RET_{unique_id}"
    order_code = f"ORD-{unique_id}"
    promo_text = f"Promo retensi {unique_id}"

    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO products (
                code, name, price_per_kg, min_order_kg, stock_status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (product_code, "Produk Retensi", 130000, 0.5, "available", old_timestamp),
        )
        connection.execute(
            """
            INSERT INTO orders (
                order_code, customer_id, buyer_type, items_text,
                fulfillment_method, schedule_type, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (order_code, customer_id, "retail", "Paha 1 kg", "lapak", "today", "completed", old_timestamp),
        )
        promo_cur = connection.execute(
            "INSERT INTO promos (content, is_active, updated_at) VALUES (?, 1, ?)",
            (promo_text, old_timestamp),
        )
        promo_id = promo_cur.lastrowid
        connection.commit()

        cleanup_old_data(retention_days=30)

        assert connection.execute(
            "SELECT COUNT(*) FROM products WHERE code = ?", (product_code,)
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM orders WHERE order_code = ?", (order_code,)
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM promos WHERE id = ?", (promo_id,)
        ).fetchone()[0] == 1
    finally:
        connection.execute("DELETE FROM products WHERE code = ?", (product_code,))
        connection.execute("DELETE FROM orders WHERE order_code = ?", (order_code,))
        connection.execute("DELETE FROM promos WHERE content = ?", (promo_text,))
        connection.commit()
        connection.close()
        delete_customer(customer_id)
