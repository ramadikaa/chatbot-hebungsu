
import sqlite3

from app.database.repository import create_customer, delete_customer
from scripts.backup_database import backup_database


def test_database_backup(tmp_path):
    customer = create_customer(
        phone_number="6281234567895",
        display_name="Backup Tester",
    )

    backup_path = tmp_path / "chatbot_test_backup.db"

    try:
        # CREATE BACKUP
        result = backup_database(backup_path)

        assert result.exists()

        # CHECK DATABASE INTEGRITY
        connection = sqlite3.connect(backup_path)

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        assert integrity == "ok"

        # CHECK TABLES
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
            """
        ).fetchall()

        table_names = [table[0] for table in tables]

        expected_tables = [
            "admin_tickets",
            "customers",
            "messages",
            "processed_messages",
            "sessions",
        ]

        for table in expected_tables:
            assert table in table_names

        # CHECK BACKUP DATA
        saved_customer = connection.execute(
            """
            SELECT phone_number, display_name
            FROM customers
            WHERE id = ?
            """,
            (customer["id"],),
        ).fetchone()

        assert saved_customer is not None
        assert saved_customer[0] == "6281234567895"
        assert saved_customer[1] == "Backup Tester"

        connection.close()

    finally:
        delete_customer(customer["id"])
