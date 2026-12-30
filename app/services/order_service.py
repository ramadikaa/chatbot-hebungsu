import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.database import repository
from app.database.connection import database_transaction, get_connection
from app.services.product_service import format_rupiah

FULFILLMENT_LABELS = {
    "lapak": "Ambil di Lapak Pasar",
    "warehouse": "Ambil di Gudang",
    "delivery": "Diantar (ojol / kurir lokal)",
}

SCHEDULE_LABELS = {
    "today": "Hari ini",
    "tomorrow": "Besok (Pre-Order)",
}


class OrderService:
    """Mengelola order draft eceran/B2B yang terhubung ke admin_tickets."""

    @staticmethod
    def _generate_temp_code() -> str:
        return f"TEMP-{uuid.uuid4().hex}"

    def create_order(
        self,
        customer_id: int,
        session_id: int | None,
        items_text: str,
        fulfillment_method: str,
        schedule_type: str,
        buyer_type: str = "retail",
        cut_notes: str | None = None,
        delivery_address: str | None = None,
        schedule_note: str | None = None,
        items_parsed: list[dict[str, Any]] | None = None,
        estimated_total: int | None = None,
        summary_override: str | None = None,
        create_ticket: bool = True,
    ) -> dict[str, Any]:
        temp_code = self._generate_temp_code()
        now_iso = datetime.now(timezone.utc).isoformat()

        # Order eceran tidak membuat tiket pause agar pelanggan tetap bebas cek harga / tambah order.
        ticket = None
        if create_ticket:
            ticket = repository.create_ticket(
                customer_id=customer_id,
                originating_session_id=session_id,
                summary=summary_override or f"Order ({buyer_type}): {items_text}",
            )

        with database_transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO orders (
                    order_code, customer_id, session_id, ticket_id,
                    buyer_type, items_text, items_json, cut_notes,
                    fulfillment_method, delivery_address,
                    schedule_type, schedule_note, estimated_total,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting_confirmation', ?, ?)
                """,
                (
                    temp_code,
                    customer_id,
                    session_id,
                    ticket["id"] if ticket else None,
                    buyer_type,
                    items_text.strip(),
                    json.dumps(items_parsed, ensure_ascii=False) if items_parsed else None,
                    cut_notes.strip() if cut_notes else None,
                    fulfillment_method,
                    delivery_address.strip() if delivery_address else None,
                    schedule_type,
                    schedule_note.strip() if schedule_note else None,
                    estimated_total,
                    now_iso,
                    now_iso,
                ),
            )
            order_id = cursor.lastrowid
            order_code = f"O-{order_id}"
            conn.execute(
                "UPDATE orders SET order_code = ? WHERE id = ?",
                (order_code, order_id),
            )
            order = dict(
                conn.execute(
                    "SELECT * FROM orders WHERE id = ?",
                    (order_id,),
                ).fetchone()
            )

        return {"order": order, "ticket": ticket}

    def get_order_by_code(self, order_code: str) -> dict[str, Any] | None:
        if not isinstance(order_code, str) or not order_code.strip():
            return None
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM orders WHERE UPPER(order_code) = ?",
                (order_code.strip().upper(),),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_order_by_ticket_id(self, ticket_id: int) -> dict[str, Any] | None:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM orders WHERE ticket_id = ? ORDER BY id DESC LIMIT 1",
                (ticket_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_latest_active_order(self, customer_id: int) -> dict[str, Any] | None:
        """Mengambil order aktif terbaru milik pelanggan (untuk lampiran bukti transfer)."""
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT * FROM orders
                WHERE customer_id = ?
                  AND status IN ('waiting_confirmation', 'confirmed')
                ORDER BY id DESC
                LIMIT 1
                """,
                (customer_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def list_active_orders(self) -> list[dict[str, Any]]:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT o.*, c.phone_number, c.display_name, t.ticket_code
                FROM orders o
                JOIN customers c ON c.id = o.customer_id
                LEFT JOIN admin_tickets t ON t.id = o.ticket_id
                WHERE o.status IN ('waiting_confirmation', 'confirmed')
                ORDER BY o.id DESC
                """
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def update_order_status(self, order_code: str, status: str) -> dict[str, Any] | None:
        valid = ("waiting_confirmation", "confirmed", "completed", "cancelled")
        if status not in valid:
            raise ValueError("Status order tidak valid.")

        now_iso = datetime.now(timezone.utc).isoformat()
        with database_transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE orders
                SET status = ?,
                    updated_at = ?,
                    closed_at = ?
                WHERE UPPER(order_code) = ?
                """,
                (
                    status,
                    now_iso,
                    now_iso if status in ("completed", "cancelled") else None,
                    order_code.strip().upper(),
                ),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM orders WHERE UPPER(order_code) = ?",
                (order_code.strip().upper(),),
            ).fetchone()
            return dict(row)

    def confirm_order_pricing(
        self,
        order_code: str,
        final_subtotal: int,
        shipping_fee: int = 0,
    ) -> dict[str, Any] | None:
        if not isinstance(final_subtotal, int) or isinstance(final_subtotal, bool) or final_subtotal <= 0:
            raise ValueError("Harga daging pasti harus lebih dari Rp0.")
        if not isinstance(shipping_fee, int) or isinstance(shipping_fee, bool) or shipping_fee < 0:
            raise ValueError("Ongkir tidak boleh negatif.")

        code = order_code.strip().upper()
        now_iso = datetime.now(timezone.utc).isoformat()
        with database_transaction() as conn:
            existing = conn.execute(
                "SELECT * FROM orders WHERE UPPER(order_code) = ?",
                (code,),
            ).fetchone()
            if not existing:
                return None

            effective_shipping = (
                shipping_fee if existing["fulfillment_method"] == "delivery" else 0
            )
            final_total = final_subtotal + effective_shipping
            conn.execute(
                """
                UPDATE orders
                SET final_subtotal = ?,
                    shipping_fee = ?,
                    final_total = ?,
                    status = 'confirmed',
                    payment_status = CASE
                        WHEN payment_status IN ('paid', 'cod') THEN payment_status
                        ELSE 'unpaid'
                    END,
                    confirmed_at = COALESCE(confirmed_at, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (final_subtotal, effective_shipping, final_total, now_iso, now_iso, existing["id"]),
            )
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (existing["id"],)).fetchone()
            return dict(row)

    def mark_order_payment(
        self,
        order_code: str,
        payment_status: str,
    ) -> dict[str, Any] | None:
        if payment_status not in ("paid", "cod"):
            raise ValueError("Status pembayaran harus 'paid' atau 'cod'.")

        code = order_code.strip().upper()
        now_iso = datetime.now(timezone.utc).isoformat()
        with database_transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE orders
                SET status = 'completed',
                    payment_status = ?,
                    paid_at = ?,
                    closed_at = ?,
                    updated_at = ?
                WHERE UPPER(order_code) = ?
                """,
                (payment_status, now_iso, now_iso, now_iso, code),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM orders WHERE UPPER(order_code) = ?",
                (code,),
            ).fetchone()
            return dict(row)

    @staticmethod
    def format_payment_bill(
        order: dict[str, Any],
        company_info: dict[str, Any] | None = None,
    ) -> str:
        code = order["order_code"]
        fulfillment = FULFILLMENT_LABELS.get(
            order.get("fulfillment_method", "lapak"),
            order.get("fulfillment_method", "-"),
        )
        if order.get("delivery_address"):
            fulfillment = f"{fulfillment} — {order['delivery_address']}"

        subtotal = int(order.get("final_subtotal") or order.get("estimated_total") or 0)
        shipping = int(order.get("shipping_fee") or 0)
        total = int(order.get("final_total") or (subtotal + shipping))

        lines = [
            f"*KONFIRMASI & TAGIHAN PESANAN {code}*",
            "",
            f"• Pesanan: {order.get('items_text', '-')}",
            f"• Potong/Giling: {order.get('cut_notes') or 'Utuh'}",
            f"• Serah terima: {fulfillment}",
            f"• Harga daging: *{format_rupiah(subtotal)}*",
        ]
        if shipping > 0:
            lines.append(f"• Ongkir: *{format_rupiah(shipping)}*")
        lines.append(f"• *TOTAL BAYAR: {format_rupiah(total)}*")

        payment_methods = (company_info or {}).get("payment_methods") or []
        if payment_methods:
            lines.append("")
            lines.append("*Metode Pembayaran:*")
            for pm in payment_methods:
                method = pm.get("method", "Pembayaran")
                details = pm.get("details", "-")
                acct = pm.get("account_name")
                extra = f" a.n. {acct}" if acct and method == "Transfer Bank" else ""
                lines.append(f"• *{method}*: {details}{extra}")

        lines.append("")
        lines.append(
            "Jika bayar *Transfer*, silakan kirim foto bukti transfer langsung ke chat ini ya. "
            "Jika *Tunai/COD*, silakan bayar saat daging diterima/diambil. Terima kasih! 🙏"
        )
        return "\n".join(lines)

    @staticmethod
    def format_order_summary(
        draft: dict[str, Any],
        active_promo: str | None = None,
    ) -> str:
        fulfillment = FULFILLMENT_LABELS.get(
            draft.get("fulfillment_method", "lapak"),
            draft.get("fulfillment_method", "-"),
        )
        if draft.get("delivery_address"):
            fulfillment = f"{fulfillment} — {draft['delivery_address']}"

        schedule = SCHEDULE_LABELS.get(
            draft.get("schedule_type", "tomorrow"),
            draft.get("schedule_type", "-"),
        )
        if draft.get("schedule_note"):
            schedule = f"{schedule} ({draft['schedule_note']})"

        lines = [
            "*CEK RINGKASAN PESANAN*",
            f"• Pesanan: {draft.get('items_text', '-')}",
            f"• Potong / Catatan: {draft.get('cut_notes') or 'Utuh'}",
            f"• Serah terima: {fulfillment}",
            f"• Jadwal: {schedule}",
        ]
        estimated = draft.get("estimated_total")
        if estimated is not None:
            lines.append(
                f"• Estimasi awal: *{format_rupiah(estimated)}* "
                "_(belum termasuk selisih timbangan & ongkir)_"
            )
        else:
            lines.append(
                "• Estimasi awal: _akan dihitung & dikonfirmasi admin_"
            )
        if active_promo:
            lines.append(
                f"• 🎉 _Promo aktif: {active_promo} (harga/bonus promo dikonfirmasi admin)_"
            )
        return "\n".join(lines)

    @staticmethod
    def format_admin_order_notification(
        order: dict[str, Any],
        customer_phone: str,
        customer_name: str | None = None,
        active_promo: str | None = None,
    ) -> str:
        code = order["order_code"]
        label_name = f" ({customer_name})" if customer_name else ""
        tipe = "Usaha / Grosir" if order.get("buyer_type") == "b2b" else "Eceran"
        fulfillment = FULFILLMENT_LABELS.get(
            order.get("fulfillment_method", "lapak"),
            order.get("fulfillment_method", "-"),
        )
        if order.get("delivery_address"):
            fulfillment = f"{fulfillment} — {order['delivery_address']}"

        schedule = SCHEDULE_LABELS.get(
            order.get("schedule_type", "tomorrow"),
            order.get("schedule_type", "-"),
        )
        if order.get("schedule_note"):
            schedule = f"{schedule} ({order['schedule_note']})"

        est = (
            format_rupiah(order["estimated_total"])
            if order.get("estimated_total") is not None
            else "Dikonfirmasi admin"
        )
        promo_line = f"Promo aktif: {active_promo}\n" if active_promo else ""

        return (
            f"*[ORDER BARU: {code}]*\n"
            f"Tipe: {tipe}\n"
            f"Dari: {customer_phone}{label_name}\n"
            f"Pesanan: {order['items_text']}\n"
            f"Potong/Catatan: {order.get('cut_notes') or '-'}\n"
            f"Serah terima: {fulfillment}\n"
            f"Jadwal: {schedule}\n"
            f"Estimasi: {est}\n"
            f"{promo_line}\n"
            f"KONFIRMASI {code} <harga_daging> [ongkir]\n"
            f"LUNAS {code} | COD {code}\n"
            f"BALAS {code} <pesan>\n"
            f"SELESAI {code}"
        )
