from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.database.connection import database_transaction, get_connection


def _now_wib_iso() -> str:
    return datetime.now(ZoneInfo(settings.timezone)).strftime("%Y-%m-%d %H:%M:%S")


class PromoService:
    """Mengelola 1 info promo aktif sederhana di SQLite."""

    def get_active_promo(self) -> dict[str, Any] | None:
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT * FROM promos
                WHERE is_active = 1
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def set_promo(self, content: str, updated_by: str | None = None) -> dict[str, Any]:
        cleaned = (content or "").strip()
        if not cleaned:
            raise ValueError("Isi promo tidak boleh kosong.")

        now_str = _now_wib_iso()
        with database_transaction() as conn:
            conn.execute("UPDATE promos SET is_active = 0 WHERE is_active = 1")
            cursor = conn.execute(
                """
                INSERT INTO promos (content, is_active, updated_at, updated_by)
                VALUES (?, 1, ?, ?)
                """,
                (cleaned, now_str, updated_by),
            )
            row = conn.execute(
                "SELECT * FROM promos WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def clear_promo(self) -> int:
        with database_transaction() as conn:
            cursor = conn.execute(
                "UPDATE promos SET is_active = 0 WHERE is_active = 1"
            )
            return cursor.rowcount
