from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.database.connection import database_transaction, get_connection

VALID_FULFILLMENT_SCOPES = ("all", "pickup", "delivery")
SCOPE_WA_LABELS = {
    "all": "",
    "pickup": "khusus ambil di toko",
    "delivery": "khusus diantar/ojol",
}


def _now_wib_iso() -> str:
    return datetime.now(ZoneInfo(settings.timezone)).strftime("%Y-%m-%d %H:%M:%S")


def _normalize_max_orders(max_orders: int | None) -> int | None:
    if max_orders is None or max_orders == "":
        return None
    if isinstance(max_orders, bool):
        raise ValueError("Batas kuota promo harus angka bulat positif.")
    val = int(max_orders)
    if val <= 0:
        raise ValueError("Batas kuota promo harus lebih dari 0.")
    return val


def normalize_fulfillment_scope(scope: str | None) -> str:
    val = (scope or "all").strip().lower()
    if val not in VALID_FULFILLMENT_SCOPES:
        raise ValueError("Syarat promo harus 'all', 'pickup', atau 'delivery'.")
    return val


def combine_fulfillment_scopes(current: str | None, incoming: str | None) -> tuple[str | None, bool]:
    """Menggabungkan syarat serah terima dua promo. Return (combined, is_conflict)."""
    a = normalize_fulfillment_scope(current)
    b = normalize_fulfillment_scope(incoming)
    if a == "all":
        return b, False
    if b == "all" or a == b:
        return a, False
    return None, True


class PromoService:
    """Mengelola satu atau lebih promo aktif (kuota & syarat serah terima opsional) di SQLite."""

    def list_active_promos(self, include_sold_out: bool = False) -> list[dict[str, Any]]:
        conn = get_connection()
        try:
            where = "WHERE is_active = 1"
            if not include_sold_out:
                where += " AND (max_orders IS NULL OR used_orders < max_orders)"
            rows = conn.execute(
                f"""
                SELECT * FROM promos
                {where}
                ORDER BY id ASC
                """
            ).fetchall()
            result: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                mx = item.get("max_orders")
                used = int(item.get("used_orders") or 0)
                item["remaining_orders"] = max(0, mx - used) if mx is not None else None
                item["is_sold_out"] = (mx is not None and used >= mx)
                item["fulfillment_scope"] = item.get("fulfillment_scope") or "all"
                result.append(item)
            return result
        finally:
            conn.close()

    def get_active_promo(self) -> dict[str, Any] | None:
        promos = self.list_active_promos(include_sold_out=False)
        return promos[-1] if promos else None

    def add_promo(
        self,
        content: str,
        max_orders: int | None = None,
        fulfillment_scope: str = "all",
        updated_by: str | None = None,
    ) -> dict[str, Any]:
        cleaned = (content or "").strip()
        if not cleaned:
            raise ValueError("Isi promo tidak boleh kosong.")
        quota = _normalize_max_orders(max_orders)
        scope = normalize_fulfillment_scope(fulfillment_scope)

        now_str = _now_wib_iso()
        with database_transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO promos (
                    content, is_active, max_orders, used_orders,
                    fulfillment_scope, updated_at, updated_by
                )
                VALUES (?, 1, ?, 0, ?, ?, ?)
                """,
                (cleaned, quota, scope, now_str, updated_by),
            )
            row = conn.execute(
                "SELECT * FROM promos WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def update_promo(
        self,
        promo_id: int,
        content: str,
        max_orders: int | None = None,
        fulfillment_scope: str = "all",
        reset_used: bool = False,
        updated_by: str | None = None,
    ) -> dict[str, Any] | None:
        cleaned = (content or "").strip()
        if not cleaned:
            raise ValueError("Isi promo tidak boleh kosong.")
        quota = _normalize_max_orders(max_orders)
        scope = normalize_fulfillment_scope(fulfillment_scope)

        now_str = _now_wib_iso()
        with database_transaction() as conn:
            if reset_used:
                cursor = conn.execute(
                    """
                    UPDATE promos
                    SET content = ?, max_orders = ?, fulfillment_scope = ?, used_orders = 0,
                        updated_at = ?, updated_by = ?
                    WHERE id = ? AND is_active = 1
                    """,
                    (cleaned, quota, scope, now_str, updated_by, promo_id),
                )
            else:
                cursor = conn.execute(
                    """
                    UPDATE promos
                    SET content = ?, max_orders = ?, fulfillment_scope = ?,
                        updated_at = ?, updated_by = ?
                    WHERE id = ? AND is_active = 1
                    """,
                    (cleaned, quota, scope, now_str, updated_by, promo_id),
                )
            if cursor.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM promos WHERE id = ?", (promo_id,)).fetchone()
            return dict(row)

    def increment_promo_usage(self, promo_ids: list[int]) -> list[int]:
        """Menambah pemakaian kuota (+1) untuk tiap promo yang diambil pada order terkonfirmasi."""
        unique_ids = []
        for pid in promo_ids or []:
            try:
                ival = int(pid)
            except (TypeError, ValueError):
                continue
            if ival not in unique_ids:
                unique_ids.append(ival)
        if not unique_ids:
            return []

        now_str = _now_wib_iso()
        incremented: list[int] = []
        with database_transaction() as conn:
            for pid in unique_ids:
                cursor = conn.execute(
                    """
                    UPDATE promos
                    SET used_orders = used_orders + 1,
                        updated_at = ?
                    WHERE id = ?
                      AND is_active = 1
                      AND (max_orders IS NULL OR used_orders < max_orders)
                    """,
                    (now_str, pid),
                )
                if cursor.rowcount > 0:
                    incremented.append(pid)
        return incremented

    def deactivate_promo(self, promo_id: int) -> bool:
        now_str = _now_wib_iso()
        with database_transaction() as conn:
            cursor = conn.execute(
                "UPDATE promos SET is_active = 0, updated_at = ? WHERE id = ? AND is_active = 1",
                (now_str, promo_id),
            )
            return cursor.rowcount > 0

    def set_promo(
        self,
        content: str,
        updated_by: str | None = None,
        max_orders: int | None = None,
        fulfillment_scope: str = "all",
    ) -> dict[str, Any]:
        """Mengganti seluruh promo aktif dengan 1 promo baru (kompatibel API lama)."""
        cleaned = (content or "").strip()
        if not cleaned:
            raise ValueError("Isi promo tidak boleh kosong.")
        quota = _normalize_max_orders(max_orders)
        scope = normalize_fulfillment_scope(fulfillment_scope)

        now_str = _now_wib_iso()
        with database_transaction() as conn:
            conn.execute("UPDATE promos SET is_active = 0 WHERE is_active = 1")
            cursor = conn.execute(
                """
                INSERT INTO promos (
                    content, is_active, max_orders, used_orders,
                    fulfillment_scope, updated_at, updated_by
                )
                VALUES (?, 1, ?, 0, ?, ?, ?)
                """,
                (cleaned, quota, scope, now_str, updated_by),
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

    @staticmethod
    def _promo_tags(promo: dict[str, Any]) -> str:
        tags: list[str] = []
        scope = promo.get("fulfillment_scope") or "all"
        scope_label = SCOPE_WA_LABELS.get(scope, "")
        if scope_label:
            tags.append(scope_label)

        mx = promo.get("max_orders")
        if mx is not None:
            used = int(promo.get("used_orders") or 0)
            rem = max(0, mx - used)
            tags.append("kuota habis" if rem <= 0 else f"sisa {rem} slot")

        return f" _({', '.join(tags)})_" if tags else ""

    @classmethod
    def format_promos_list(cls, promos: list[dict[str, Any]]) -> str:
        if not promos:
            return ""
        if len(promos) == 1:
            return f"{promos[0]['content']}{cls._promo_tags(promos[0])}"
        return "\n".join(
            f"{idx}. {p['content']}{cls._promo_tags(p)}"
            for idx, p in enumerate(promos, start=1)
        )

    @staticmethod
    def format_promos_inline(promos: list[dict[str, Any]]) -> str:
        if not promos:
            return ""
        if len(promos) == 1:
            return promos[0]["content"]
        return " | ".join(f"{idx}) {p['content']}" for idx, p in enumerate(promos, start=1))
