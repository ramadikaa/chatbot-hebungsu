import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.database.connection import database_transaction, get_connection

STOCK_DISPLAY: dict[str, tuple[str, str]] = {
    "available": ("🟢", "Tersedia"),
    "low": ("🟡", "Menipis"),
    "out_of_stock": ("🔴", "Habis"),
}

STATUS_ALIASES: dict[str, str] = {
    "TERSEDIA": "available",
    "ADA": "available",
    "READY": "available",
    "AVAILABLE": "available",
    "MENIPIS": "low",
    "DIKIT": "low",
    "SEDIKIT": "low",
    "LOW": "low",
    "HABIS": "out_of_stock",
    "KOSONG": "out_of_stock",
    "OUT": "out_of_stock",
    "OUT_OF_STOCK": "out_of_stock",
}

PRODUCT_ALIASES: dict[str, list[str]] = {
    "HAS_DALAM": ["has dalam", "tenderloin"],
    "HAS_LUAR": ["has luar", "sirloin"],
    "PAHA": ["daging paha", "paha", "daging rendang"],
    "SENGKEL": ["sengkel", "shank"],
    "SANDUNG": ["sandung lamur", "sandung", "brisket"],
    "TETELAN": ["tetelan"],
    "TULANG": ["tulang sop", "tulang iga", "tulang", "iga"],
    "GILING": ["daging giling", "giling"],
    "HATI": ["hati sapi", "hati"],
}

MONTHS_ID = [
    "", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]


def format_rupiah(amount: int | float) -> str:
    return f"Rp{int(round(amount)):,}".replace(",", ".")


def format_kg(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return str(value).replace(".", ",")


def _now_wib_iso() -> str:
    return datetime.now(ZoneInfo(settings.timezone)).strftime("%Y-%m-%d %H:%M:%S")


def format_timestamp_id(raw: str | None) -> str:
    if not raw:
        return "-"
    cleaned = raw.replace("T", " ").split(".")[0].split("+")[0].strip()
    try:
        dt = datetime.strptime(cleaned, "%Y-%m-%d %H:%M:%S")
        return f"{dt.day} {MONTHS_ID[dt.month]} {dt.year}, {dt.strftime('%H:%M')}"
    except ValueError:
        return cleaned


def normalize_stock_status(raw_status: str) -> str | None:
    if not isinstance(raw_status, str):
        return None
    return STATUS_ALIASES.get(raw_status.strip().upper())


def parse_price_input(raw_price: str | int) -> int | None:
    if isinstance(raw_price, int):
        return raw_price if raw_price >= 0 else None
    digits = re.sub(r"\D", "", str(raw_price))
    if not digits:
        return None
    return int(digits)


class ProductService:
    """Mengelola katalog produk daging harian di SQLite."""

    def list_products(self, active_only: bool = True) -> list[dict[str, Any]]:
        conn = get_connection()
        try:
            if active_only:
                rows = conn.execute(
                    """
                    SELECT * FROM products
                    WHERE is_active = 1
                    ORDER BY sort_order ASC, id ASC
                    """
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM products ORDER BY sort_order ASC, id ASC"
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_product_by_code(self, code: str) -> dict[str, Any] | None:
        if not isinstance(code, str) or not code.strip():
            return None
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM products WHERE UPPER(code) = ?",
                (code.strip().upper(),),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def create_product(
        self,
        *,
        code: str,
        name: str,
        price_per_kg: int,
        min_order_kg: float = 0.5,
        category: str = "daging",
        stock_status: str = "available",
        cooking_notes: str | None = None,
        b2b_note: str | None = None,
        updated_by: str = "admin-ui",
    ) -> dict[str, Any]:
        clean_code = re.sub(r"[^A-Z0-9_]", "_", (code or "").strip().upper()).strip("_")
        if not clean_code:
            raise ValueError("Kode produk wajib diisi (huruf/angka).")
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Nama produk wajib diisi.")
        if price_per_kg < 0:
            raise ValueError("Harga tidak boleh negatif.")
        if min_order_kg <= 0:
            raise ValueError("Minimal beli harus lebih dari 0.")
        normalized_status = normalize_stock_status(stock_status) or stock_status
        if normalized_status not in ("available", "low", "out_of_stock"):
            raise ValueError("Status stok tidak valid.")
        if self.get_product_by_code(clean_code):
            raise ValueError(f"Kode produk '{clean_code}' sudah ada.")

        now_str = _now_wib_iso()
        with database_transaction() as conn:
            max_sort = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) FROM products"
            ).fetchone()[0]
            cursor = conn.execute(
                """
                INSERT INTO products (
                    code, name, category, price_per_kg, min_order_kg,
                    stock_status, cooking_notes, b2b_note, is_active,
                    sort_order, updated_at, updated_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    clean_code,
                    clean_name,
                    (category or "daging").strip().lower(),
                    int(price_per_kg),
                    float(min_order_kg),
                    normalized_status,
                    (cooking_notes or "").strip() or None,
                    (b2b_note or "").strip() or None,
                    int(max_sort) + 1,
                    now_str,
                    updated_by,
                ),
            )
            row = conn.execute(
                "SELECT * FROM products WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def set_product_active(
        self,
        code: str,
        is_active: bool,
        updated_by: str = "admin-ui",
    ) -> dict[str, Any] | None:
        now_str = _now_wib_iso()
        with database_transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE products
                SET is_active = ?,
                    updated_at = ?,
                    updated_by = ?
                WHERE UPPER(code) = ?
                """,
                (1 if is_active else 0, now_str, updated_by, code.strip().upper()),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM products WHERE UPPER(code) = ?",
                (code.strip().upper(),),
            ).fetchone()
            return dict(row)

    def get_last_updated_at(self) -> str | None:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT MAX(updated_at) AS latest FROM products WHERE is_active = 1"
            ).fetchone()
            return row["latest"] if row and row["latest"] else None
        finally:
            conn.close()

    def find_product_in_text(self, text: str) -> dict[str, Any] | None:
        normalized = re.sub(r"\s+", " ", (text or "").lower()).strip()
        if not normalized:
            return None

        products = self.list_products(active_only=True)
        # Cek kode atau alias spesifik lebih dulu (urutan terpanjang dulu).
        candidates: list[tuple[int, dict[str, Any]]] = []
        for product in products:
            code = product["code"].upper()
            aliases = list(PRODUCT_ALIASES.get(code, []))
            aliases.append(product["name"].lower())
            aliases.append(code.lower().replace("_", " "))
            for alias in aliases:
                if alias and alias in normalized:
                    candidates.append((len(alias), product))

        if not candidates:
            return None
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        return candidates[0][1]

    def update_price(
        self,
        code: str,
        price_per_kg: int,
        updated_by: str | None = None,
    ) -> dict[str, Any] | None:
        if price_per_kg < 0:
            raise ValueError("Harga tidak boleh negatif.")
        now_str = _now_wib_iso()
        with database_transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE products
                SET price_per_kg = ?,
                    updated_at = ?,
                    updated_by = ?
                WHERE UPPER(code) = ?
                """,
                (price_per_kg, now_str, updated_by, code.strip().upper()),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM products WHERE UPPER(code) = ?",
                (code.strip().upper(),),
            ).fetchone()
            return dict(row)

    def update_stock_status(
        self,
        code: str,
        raw_status: str,
        updated_by: str | None = None,
    ) -> dict[str, Any] | None:
        status = normalize_stock_status(raw_status)
        if not status:
            raise ValueError(
                "Status stok tidak valid. Gunakan: TERSEDIA, MENIPIS, atau HABIS."
            )
        now_str = _now_wib_iso()
        with database_transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE products
                SET stock_status = ?,
                    updated_at = ?,
                    updated_by = ?
                WHERE UPPER(code) = ?
                """,
                (status, now_str, updated_by, code.strip().upper()),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM products WHERE UPPER(code) = ?",
                (code.strip().upper(),),
            ).fetchone()
            return dict(row)

    def bulk_update(
        self,
        lines: list[str],
        updated_by: str | None = None,
    ) -> dict[str, Any]:
        """Memproses update multi-baris: `<KODE> <HARGA> [STATUS]`."""
        updated: list[dict[str, Any]] = []
        errors: list[str] = []

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                errors.append(f"Format salah: '{line}'")
                continue

            code = parts[0].upper()
            existing = self.get_product_by_code(code)
            if not existing:
                errors.append(f"Kode tidak ditemukan: {code}")
                continue

            price = parse_price_input(parts[1])
            if price is None:
                errors.append(f"Harga tidak valid pada '{line}'")
                continue

            status_value = existing["stock_status"]
            if len(parts) >= 3:
                parsed_status = normalize_stock_status(parts[2])
                if not parsed_status:
                    errors.append(f"Status tidak valid pada '{line}'")
                    continue
                status_value = parsed_status

            now_str = _now_wib_iso()
            with database_transaction() as conn:
                conn.execute(
                    """
                    UPDATE products
                    SET price_per_kg = ?,
                        stock_status = ?,
                        updated_at = ?,
                        updated_by = ?
                    WHERE UPPER(code) = ?
                    """,
                    (price, status_value, now_str, updated_by, code),
                )
                row = conn.execute(
                    "SELECT * FROM products WHERE UPPER(code) = ?",
                    (code,),
                ).fetchone()
                updated.append(dict(row))

        return {"updated": updated, "errors": errors}

    def estimate_items_total(
        self,
        items_text: str,
    ) -> tuple[int | None, list[dict[str, Any]]]:
        """Menghitung estimasi awal dari teks bebas, misal: 'paha 1 kg, giling 0,5 kg'."""
        text = (items_text or "").lower()
        if not text:
            return None, []

        products = self.list_products(active_only=True)
        matched_items: list[dict[str, Any]] = []
        total = 0

        # Normalisasi koma desimal Indonesia (contoh: 0,5 kg -> 0.5 kg)
        # sebelum memecah klausa berdasarkan tanda koma.
        text = re.sub(r"(\d),(\d)", r"\1.\2", text)

        # Pecah per klausa koma / "dan" / "sama" / baris baru
        clauses = re.split(r"[,;\n]+|\bdan\b|\bsama\b|\+", text)
        for clause in clauses:
            clause = clause.strip()
            if not clause:
                continue

            qty_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|kilo|ons|gr|gram)?\b", clause)
            if not qty_match:
                continue

            qty = float(qty_match.group(1).replace(",", "."))
            unit = (qty_match.group(2) or "kg").lower()
            if unit == "ons":
                qty_kg = qty / 10.0
            elif unit in ("gr", "gram"):
                qty_kg = qty / 1000.0
            else:
                qty_kg = qty

            if qty_kg <= 0:
                continue

            product = self._match_clause_product(clause, products)
            if not product:
                continue

            subtotal = int(round(product["price_per_kg"] * qty_kg))
            total += subtotal
            matched_items.append(
                {
                    "code": product["code"],
                    "name": product["name"],
                    "qty_kg": qty_kg,
                    "price_per_kg": product["price_per_kg"],
                    "subtotal": subtotal,
                }
            )

        if not matched_items:
            return None, []
        return total, matched_items

    @staticmethod
    def _match_clause_product(
        clause: str,
        products: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        best: tuple[int, dict[str, Any]] | None = None
        for product in products:
            code = product["code"].upper()
            aliases = list(PRODUCT_ALIASES.get(code, []))
            aliases.append(product["name"].lower())
            aliases.append(code.lower().replace("_", " "))
            for alias in aliases:
                if alias and alias in clause:
                    if best is None or len(alias) > best[0]:
                        best = (len(alias), product)
        return best[1] if best else None

    def format_catalog_text(
        self,
        intro: str = "*KATALOG & HARGA HARI INI*",
        outro: str = "Ketik *2* untuk langsung pesan, atau tulis nama potongan untuk info masakan.",
        disclaimer: str = "Harga & berat timbangan asli dikonfirmasi admin saat pemesanan.",
    ) -> str:
        products = self.list_products(active_only=True)
        if not products:
            return ""

        last_updated = format_timestamp_id(self.get_last_updated_at())
        lines = [intro, f"_Update terakhir: {last_updated}_", ""]

        for product in products:
            icon, label = STOCK_DISPLAY.get(product["stock_status"], ("⚪", "-"))
            price = format_rupiah(product["price_per_kg"])
            min_kg = product["min_order_kg"]

            suffix = ""
            if product["stock_status"] == "low":
                suffix = f" _(Menipis)_"
            elif product["stock_status"] == "out_of_stock":
                suffix = f" _(Habis)_"
            elif min_kg and min_kg != 0.5:
                suffix = f" _(min {format_kg(min_kg)} kg)_"
            else:
                suffix = f" _(min {format_kg(min_kg)} kg)_"

            lines.append(f"{icon} {product['name']} — {price}/kg{suffix}")

        lines.extend(
            [
                "",
                f"_*{disclaimer}_",
                "_*Untuk harga grosir/usaha, ketik *3*._",
                "",
                outro,
            ]
        )
        return "\n".join(lines)

    def format_admin_list(self) -> str:
        products = self.list_products(active_only=False)
        if not products:
            return "Belum ada produk di database."

        last_updated = format_timestamp_id(self.get_last_updated_at())
        lines = [
            "*DAFTAR PRODUK & STOK (ADMIN)*",
            f"_Update terakhir: {last_updated}_",
            "",
        ]
        for product in products:
            _, status_label = STOCK_DISPLAY.get(product["stock_status"], ("", "-"))
            lines.append(
                f"• `{product['code']}` | {product['name']} | "
                f"{format_rupiah(product['price_per_kg'])}/kg | {status_label}"
            )
        lines.extend(
            [
                "",
                "Contoh update:",
                "`HARGA PAHA 135000`",
                "`STOK SENGKEL HABIS`",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def format_product_detail(product: dict[str, Any]) -> str:
        icon, status_label = STOCK_DISPLAY.get(product["stock_status"], ("⚪", "-"))
        lines = [
            f"*{product['name']}*",
            f"• Harga hari ini: *{format_rupiah(product['price_per_kg'])}/kg*",
            f"• Minimal beli: {format_kg(product['min_order_kg'])} kg",
            f"• Status stok: {icon} {status_label}",
        ]
        if product.get("cooking_notes"):
            lines.append(f"• Cocok untuk: {product['cooking_notes']}")
        if product.get("b2b_note"):
            lines.append(f"• Catatan usaha: {product['b2b_note']}")
        lines.extend(
            [
                f"_Update terakhir: {format_timestamp_id(product.get('updated_at'))}_",
                "",
                "Mau langsung pesan? Ketik *2* (eceran) atau *3* (usaha/grosir).",
            ]
        )
        return "\n".join(lines)
