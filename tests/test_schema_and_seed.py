import sqlite3
import uuid

import pytest

from app.database.connection import get_connection, initialize_database
from scripts.seed_products import SEED_PRODUCTS, seed_products


def test_new_tables_and_wa_chat_id_exist():
    initialize_database()
    conn = get_connection()
    try:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "products" in tables
        assert "orders" in tables
        assert "promos" in tables

        customer_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(customers)").fetchall()
        }
        assert "wa_chat_id" in customer_cols
    finally:
        conn.close()


def test_products_check_constraints_reject_invalid_values():
    initialize_database()
    conn = get_connection()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO products (code, name, price_per_kg, min_order_kg, stock_status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (f"BAD_{uuid.uuid4().hex[:6]}", "Produk Invalid", 100000, 0.5, "unknown"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO products (code, name, price_per_kg, min_order_kg, stock_status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (f"NEG_{uuid.uuid4().hex[:6]}", "Harga Negatif", -5000, 0.5, "available"),
            )
    finally:
        conn.rollback()
        conn.close()


def test_orders_and_promos_check_constraints():
    initialize_database()
    conn = get_connection()
    phone = f"62899{uuid.uuid4().int % 10000000:07d}"
    try:
        cur = conn.execute(
            "INSERT INTO customers (phone_number, display_name) VALUES (?, ?)",
            (phone, "Order Tester"),
        )
        customer_id = cur.lastrowid

        # Valid order succeeds
        conn.execute(
            """
            INSERT INTO orders (
                order_code, customer_id, buyer_type, items_text,
                fulfillment_method, schedule_type, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"ORD-{uuid.uuid4().hex[:6].upper()}",
                customer_id,
                "retail",
                "Daging Paha 1 kg",
                "lapak",
                "tomorrow",
                "waiting_confirmation",
            ),
        )

        # Invalid fulfillment method fails
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO orders (
                    order_code, customer_id, buyer_type, items_text,
                    fulfillment_method, schedule_type, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"ORD-{uuid.uuid4().hex[:6].upper()}",
                    customer_id,
                    "retail",
                    "Sengkel 1 kg",
                    "drone",
                    "today",
                    "waiting_confirmation",
                ),
            )

        # Invalid promo is_active fails
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO promos (content, is_active) VALUES (?, ?)",
                ("Promo invalid", 2),
            )
    finally:
        conn.rollback()
        conn.close()


def test_seed_products_is_idempotent():
    initialize_database()
    first = seed_products()
    second = seed_products()

    assert first["inserted"] >= 0
    assert second["inserted"] == 0
    assert second["total"] == len(SEED_PRODUCTS)
    assert second["total"] == 9
