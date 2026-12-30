from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.database.connection import (
    database_transaction,
    get_connection,
    migrate_store_status_table,
)
from app.services.product_service import MONTHS_ID

DAYS_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def _now_wib_iso() -> str:
    return datetime.now(ZoneInfo(settings.timezone)).strftime("%Y-%m-%d %H:%M:%S")


def format_reopen_date_id(raw: str | None) -> str:
    if not raw or not str(raw).strip():
        return ""
    cleaned = str(raw).strip()
    try:
        d = date.fromisoformat(cleaned)
        return f"{DAYS_ID[d.weekday()]}, {d.day} {MONTHS_ID[d.month]} {d.year}"
    except ValueError:
        return cleaned


class StoreStatusService:
    """Mengelola status buka / libur sementara toko di SQLite (1 baris id=1)."""

    def __init__(self) -> None:
        migrate_store_status_table()

    def get_status(self) -> dict[str, Any]:
        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM store_status WHERE id = 1").fetchone()
            if not row:
                return {
                    "id": 1,
                    "is_closed": False,
                    "reason": "",
                    "reopen_date": "",
                    "reopen_date_label": "",
                    "allow_po": True,
                    "updated_at": None,
                    "updated_by": None,
                }
            data = dict(row)
            return {
                "id": int(data["id"]),
                "is_closed": bool(data.get("is_closed")),
                "reason": (data.get("reason") or "").strip(),
                "reopen_date": (data.get("reopen_date") or "").strip(),
                "reopen_date_label": format_reopen_date_id(data.get("reopen_date")),
                "allow_po": bool(data.get("allow_po", 1)),
                "updated_at": data.get("updated_at"),
                "updated_by": data.get("updated_by"),
            }
        finally:
            conn.close()

    def set_status(
        self,
        *,
        is_closed: bool,
        reason: str | None = None,
        reopen_date: str | None = None,
        allow_po: bool = True,
        updated_by: str | None = None,
    ) -> dict[str, Any]:
        clean_reason = (reason or "").strip() if is_closed else ""
        clean_reopen = (reopen_date or "").strip() if is_closed else ""
        now_str = _now_wib_iso()
        with database_transaction() as conn:
            conn.execute(
                """
                INSERT INTO store_status (id, is_closed, reason, reopen_date, allow_po, updated_at, updated_by)
                VALUES (1, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    is_closed = excluded.is_closed,
                    reason = excluded.reason,
                    reopen_date = excluded.reopen_date,
                    allow_po = excluded.allow_po,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
                """,
                (
                    1 if is_closed else 0,
                    clean_reason or None,
                    clean_reopen or None,
                    1 if allow_po else 0,
                    now_str,
                    updated_by,
                ),
            )
        return self.get_status()

    @staticmethod
    def format_closure_banner(status: dict[str, Any]) -> str:
        if not status or not status.get("is_closed"):
            return ""
        reason = (status.get("reason") or "").strip()
        reopen = (status.get("reopen_date_label") or format_reopen_date_id(status.get("reopen_date"))).strip()
        allow_po = bool(status.get("allow_po", True))

        header = "📢 *INFO TOKO LIBUR / TUTUP SEMENTARA*"
        lines = [header]
        if reason:
            lines.append(f"• Keterangan: {reason}")
        if reopen:
            lines.append(f"• Buka / Open Order lagi: *{reopen}*")
        else:
            lines.append("• Jadwal buka kembali akan diumumkan admin.")

        if allow_po:
            lines.append("• Anda tetap bisa cek katalog (*1*) atau titip *PO* (*2*) untuk diproses saat toko buka kembali. 🙏")
        else:
            lines.append("• Pemesanan sementara *ditutup*. Anda tetap bisa cek katalog (*1*), promo (*6*), atau info lokasi (*4*). 🙏")
        return "\n".join(lines)
