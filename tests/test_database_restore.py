
import sqlite3

from app.database.repository import (
    create_customer,
    delete_customer,
)
from scripts.backup_database import backup_database
from scripts.restore_database import restore_database


def test_database_restore(tmp_path):
    customer = create_customer(
        phone_number="6281234567896",
        display_name="Restore Tester",
    )

    backup_path = tmp_path / "backup.db"
    restored_path = tmp_path / "restored.db"

    try:
        # CREATE BACKUP
        backup_database(backup_path)

        # RESTORE TO A SEPARATE DATABASE
        result = restore_database(
            backup_path=backup_path,
            destination_path=restored_path,
        )

        assert result.exists()

        # CHECK RESTORED DATA
        connection = sqlite3.connect(restored_path)

        saved_customer = connection.execute(
            """
            SELECT phone_number, display_name
            FROM customers
            WHERE id = ?
            """,
            (customer["id"],),
        ).fetchone()

        assert saved_customer is not None
        assert saved_customer[0] == "6281234567896"
        assert saved_customer[1] == "Restore Tester"

        # CHECK DATABASE INTEGRITY
        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        assert integrity == "ok"

        # CHECK FOREIGN KEYS
        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert foreign_key_errors == []

        connection.close()

    finally:
        delete_customer(customer["id"])
