import re
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger
from app.database import repository
from app.services.customer_service import CustomerService
from app.services.fonnte_service import FonnteService
from app.services.knowledge_service import KnowledgeService
from app.services.message_service import MessageService
from app.services.order_service import OrderService
from app.services.product_service import (
    ProductService,
    STOCK_DISPLAY,
    format_rupiah,
    parse_price_input,
)
from app.services.promo_service import PromoService
from app.services.response_builder import ResponseBuilder
from app.services.whatsapp_service import FonnteProvider, WhatsAppProvider

logger = get_logger("admin")


class AdminService:
    """
    Mengelola seluruh perintah WhatsApp Admin PD. Daging Sapi HE Bungsu:
    - Katalog & Stok harian: DAFTAR, HARGA, STOK, UPDATE
    - Promo: PROMO <isi>, PROMO HAPUS
    - Order & Tiket: ORDER, BALAS, CEK, SELESAI (mendukung ORD-xxx & TKT-xxx)
    - Panduan: BANTUAN
    """

    CODE_GROUP = r"((?:O|T|ORD|TKT)-[A-Z0-9-]+)"
    BALAS_PATTERN = re.compile(rf"^BALAS\s+{CODE_GROUP}\s+(.+)$", re.IGNORECASE | re.DOTALL)
    CEK_PATTERN = re.compile(rf"^CEK\s+{CODE_GROUP}$", re.IGNORECASE)
    SELESAI_PATTERN = re.compile(rf"^SELESAI\s+{CODE_GROUP}$", re.IGNORECASE)
    KONFIRMASI_PATTERN = re.compile(
        rf"^KONFIRMASI\s+{CODE_GROUP}\s+([\d.,]+)(?:\s+([\d.,]+))?$",
        re.IGNORECASE,
    )
    LUNAS_PATTERN = re.compile(rf"^(?:LUNAS|SUDAH\s+BAYAR)\s+{CODE_GROUP}$", re.IGNORECASE)
    COD_PATTERN = re.compile(rf"^COD\s+{CODE_GROUP}$", re.IGNORECASE)
    HARGA_PATTERN = re.compile(r"^HARGA\s+([A-Z0-9_]+)\s+(.+)$", re.IGNORECASE)
    STOK_PATTERN = re.compile(r"^STOK\s+([A-Z0-9_]+)\s+([A-Z_]+)$", re.IGNORECASE)
    UPDATE_PATTERN = re.compile(r"^UPDATE\s*\n(.+)$", re.IGNORECASE | re.DOTALL)
    PROMO_SET_PATTERN = re.compile(r"^PROMO\s+(.+)$", re.IGNORECASE | re.DOTALL)

    def __init__(
        self,
        customer_service: CustomerService | None = None,
        message_service: MessageService | None = None,
        fonnte_service: FonnteService | None = None,
        whatsapp_provider: WhatsAppProvider | None = None,
        product_service: ProductService | None = None,
        promo_service: PromoService | None = None,
        order_service: OrderService | None = None,
        knowledge_service: KnowledgeService | None = None,
    ):
        self.customer_service = customer_service or CustomerService()
        self.message_service = message_service or MessageService()
        self.fonnte_service = fonnte_service
        if whatsapp_provider is not None:
            self.whatsapp_provider: WhatsAppProvider = whatsapp_provider
        else:
            self.whatsapp_provider = FonnteProvider(fonnte_service or FonnteService())
        self.products = product_service or ProductService()
        self.promos = promo_service or PromoService()
        self.orders = order_service or OrderService()
        self.knowledge = knowledge_service or KnowledgeService()
        self.builder = ResponseBuilder(self.knowledge)

    def get_admin_numbers(self) -> list[str]:
        normalized: list[str] = []
        for raw_number in settings.admin_number_list:
            try:
                normalized.append(self.customer_service.normalize_phone_number(raw_number))
            except ValueError:
                continue
        return normalized

    def is_admin(self, phone_number: str) -> bool:
        try:
            normalized = self.customer_service.normalize_phone_number(phone_number)
        except ValueError:
            return False
        return normalized in self.get_admin_numbers()

    def get_active_ticket(self, customer_id: int) -> dict[str, Any] | None:
        auto_closed = repository.auto_close_stale_tickets(settings.ticket_auto_close_hours)
        for closed in auto_closed:
            logger.info(
                "Tiket auto-close karena idle >=%sj: code=%s",
                settings.ticket_auto_close_hours,
                closed["ticket_code"],
            )
        return repository.get_active_ticket(customer_id)

    def get_admin_help_text(self) -> str:
        try:
            configured = self.knowledge.get_bot_config().get("admin", {}).get("help_text")
            if configured:
                return configured
        except Exception:
            pass
        return (
            "Panduan Perintah Admin:\n"
            "- DAFTAR : Lihat semua produk, harga & status\n"
            "- HARGA <KODE> <ANGKA> : Ubah harga/kg 1 produk\n"
            "- STOK <KODE> <TERSEDIA|MENIPIS|HABIS> : Ubah status stok\n"
            "- UPDATE (multi-baris) : Update banyak produk sekaligus\n"
            "- PROMO <isi> / PROMO HAPUS : Atur promo aktif\n"
            "- ORDER : Lihat order/tiket aktif\n"
            "- KONFIRMASI <KODE> <HARGA> [ONGKIR] : Set harga pasti & kirim tagihan\n"
            "- LUNAS <KODE> / COD <KODE> : Tandai sudah bayar/COD & selesai\n"
            "- BALAS <KODE> <pesan> : Membalas pelanggan\n"
            "- CEK <KODE> : Melihat status order/tiket\n"
            "- SELESAI <KODE> : Menutup order/tiket & aktifkan bot lagi\n"
            "- BANTUAN : Menampilkan panduan ini."
        )

    def parse_admin_command(self, message: str) -> dict[str, Any]:
        text = (message or "").strip()
        upper = text.upper()

        if upper in ("BANTUAN", "HELP"):
            return {"command": "BANTUAN"}
        if upper == "DAFTAR":
            return {"command": "DAFTAR"}
        if upper in ("ORDER", "PESANAN"):
            return {"command": "ORDER"}
        if upper == "PROMO HAPUS":
            return {"command": "PROMO_CLEAR"}

        update_match = self.UPDATE_PATTERN.match(text)
        if update_match:
            lines = [ln.strip() for ln in update_match.group(1).splitlines() if ln.strip()]
            return {"command": "UPDATE", "lines": lines}

        harga_match = self.HARGA_PATTERN.match(text)
        if harga_match:
            return {
                "command": "HARGA",
                "code": harga_match.group(1).upper(),
                "raw_price": harga_match.group(2).strip(),
            }

        stok_match = self.STOK_PATTERN.match(text)
        if stok_match:
            return {
                "command": "STOK",
                "code": stok_match.group(1).upper(),
                "raw_status": stok_match.group(2).upper(),
            }

        promo_match = self.PROMO_SET_PATTERN.match(text)
        if promo_match:
            return {"command": "PROMO_SET", "content": promo_match.group(1).strip()}

        konfirmasi_match = self.KONFIRMASI_PATTERN.match(text)
        if konfirmasi_match:
            return {
                "command": "KONFIRMASI",
                "ticket_code": konfirmasi_match.group(1).upper(),
                "raw_subtotal": konfirmasi_match.group(2).strip(),
                "raw_shipping": (konfirmasi_match.group(3) or "0").strip(),
            }

        lunas_match = self.LUNAS_PATTERN.match(text)
        if lunas_match:
            return {"command": "LUNAS", "ticket_code": lunas_match.group(1).upper()}

        cod_match = self.COD_PATTERN.match(text)
        if cod_match:
            return {"command": "COD", "ticket_code": cod_match.group(1).upper()}

        balas_match = self.BALAS_PATTERN.match(text)
        if balas_match:
            return {
                "command": "BALAS",
                "ticket_code": balas_match.group(1).upper(),
                "reply_message": balas_match.group(2).strip(),
            }

        cek_match = self.CEK_PATTERN.match(text)
        if cek_match:
            return {"command": "CEK", "ticket_code": cek_match.group(1).upper()}

        selesai_match = self.SELESAI_PATTERN.match(text)
        if selesai_match:
            return {"command": "SELESAI", "ticket_code": selesai_match.group(1).upper()}

        return {"command": "UNKNOWN"}

    def _resolve_ticket_and_order(
        self,
        code: str,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        upper = code.strip().upper()
        if upper.startswith(("O-", "ORD-")):
            order = self.orders.get_order_by_code(upper)
            if not order:
                return None, None
            ticket = (
                repository.get_ticket_by_id(order["ticket_id"])
                if order.get("ticket_id")
                else None
            )
            return ticket, order

        ticket = repository.get_ticket_by_code(upper)
        if not ticket:
            return None, None
        order = self.orders.get_order_by_ticket_id(ticket["id"])
        return ticket, order

    async def _send_if_configured(
        self,
        target: str,
        message: str,
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.whatsapp_provider.is_configured:
            return {
                "success": False,
                "skipped": True,
                "reason": "PROVIDER_NOT_CONFIGURED",
            }
        return await self.whatsapp_provider.send_message(
            target=target,
            message=message,
            chat_id=chat_id,
        )

    async def notify_admins(self, message: str) -> None:
        for admin_phone in self.get_admin_numbers():
            await self._send_if_configured(target=admin_phone, message=message)

    async def request_admin_handover(
        self,
        customer_id: int,
        customer_phone: str,
        session_id: int | None = None,
        summary: str | None = None,
    ) -> dict[str, Any]:
        existing_ticket = self.get_active_ticket(customer_id)
        is_new = existing_ticket is None

        if existing_ticket is None:
            ticket = repository.create_ticket(
                customer_id=customer_id,
                originating_session_id=session_id,
                summary=summary or "Pelanggan meminta bantuan admin.",
            )
            logger.info("Tiket admin dibuat: code=%s customer_id=%s", ticket["ticket_code"], customer_id)
        else:
            ticket = existing_ticket

        ticket_code = ticket["ticket_code"]
        customer_response = (
            f"Baik, permintaan Anda sudah kami teruskan ke admin (*{ticket_code}*).\n\n"
            "Mohon tunggu balasan admin melalui nomor WhatsApp ini ya. 🙏"
        )
        admin_notification = (
            f"*[TIKET BARU: {ticket_code}]*\n"
            f"Pelanggan: {customer_phone}\n"
            f"Ringkasan: {ticket.get('summary') or '-'}\n\n"
            f"BALAS {ticket_code} <pesan>\n"
            f"SELESAI {ticket_code}"
        )

        if is_new:
            await self.notify_admins(admin_notification)

        return {
            "ticket": ticket,
            "is_new_ticket": is_new,
            "customer_response": customer_response,
            "admin_notification": admin_notification,
        }

    async def _forward_media_or_text(
        self,
        *,
        ref_code: str,
        customer_phone: str,
        message: str,
        targets: list[str],
        media: dict[str, Any] | None = None,
        has_media: bool = False,
    ) -> None:
        caption = (
            f"*[BUKTI/LAMPIRAN - {ref_code}]*\n"
            f"Dari: {customer_phone}\n"
            f"Catatan: {message}\n\n"
            f"BALAS {ref_code} <pesan>\n"
            f"SELESAI {ref_code}"
        )
        fallback_notice = (
            f"*[LAMPIRAN PELANGGAN - {ref_code}]*\n"
            f"Dari: {customer_phone}\n"
            f"Pelanggan mengirim foto/dokumen (kemungkinan bukti transfer).\n"
            f"Catatan: {message}\n"
            f"Silakan cek langsung di WhatsApp Toko.\n\n"
            f"BALAS {ref_code} <pesan>\n"
            f"SELESAI {ref_code}"
        )
        is_image = (
            isinstance(media, dict)
            and bool(media.get("url"))
            and str(media.get("mimetype") or "").startswith("image/")
        )

        for admin_phone in targets:
            if is_image and self.whatsapp_provider.is_configured:
                img_res = await self.whatsapp_provider.send_image(
                    target=admin_phone,
                    media_url=media["url"],
                    mimetype=media.get("mimetype", "image/jpeg"),
                    filename=media.get("filename", "bukti.jpg"),
                    caption=caption,
                )
                if img_res.get("success"):
                    continue
                logger.warning(
                    "Forward gambar gagal (%s), fallback notif teks ke admin=%s",
                    img_res.get("error_code"),
                    admin_phone,
                )
                await self._send_if_configured(target=admin_phone, message=fallback_notice)
            elif has_media:
                await self._send_if_configured(target=admin_phone, message=fallback_notice)
            else:
                text_notice = (
                    f"*[PESAN PELANGGAN - {ref_code}]*\n"
                    f"Dari: {customer_phone}\n"
                    f"Pesan: {message}\n\n"
                    f"BALAS {ref_code} <pesan>"
                )
                await self._send_if_configured(target=admin_phone, message=text_notice)

    async def forward_order_media_to_admin(
        self,
        order: dict[str, Any],
        customer_phone: str,
        message: str,
        media: dict[str, Any] | None = None,
        has_media: bool = True,
    ) -> None:
        await self._forward_media_or_text(
            ref_code=order["order_code"],
            customer_phone=customer_phone,
            message=message,
            targets=self.get_admin_numbers(),
            media=media,
            has_media=has_media,
        )

    async def forward_customer_message_to_admin(
        self,
        ticket: dict[str, Any],
        customer_phone: str,
        message: str,
        media: dict[str, Any] | None = None,
        has_media: bool = False,
    ) -> None:
        order = self.orders.get_order_by_ticket_id(ticket["id"])
        ref_code = order["order_code"] if order else ticket["ticket_code"]
        repository.touch_ticket_activity(ticket["id"], actor="customer")
        assigned_admin = ticket.get("assigned_admin_phone")
        targets = [assigned_admin] if assigned_admin else self.get_admin_numbers()
        await self._forward_media_or_text(
            ref_code=ref_code,
            customer_phone=customer_phone,
            message=message,
            targets=targets,
            media=media,
            has_media=has_media,
        )

    def _execute_catalog_or_promo_command(
        self,
        parsed: dict[str, Any],
        admin_phone: str,
    ) -> dict[str, Any] | None:
        command = parsed["command"]

        if command == "BANTUAN":
            return {"success": True, "command": command, "response": self.get_admin_help_text()}

        if command == "DAFTAR":
            return {"success": True, "command": command, "response": self.products.format_admin_list()}

        if command == "ORDER":
            active_orders = self.orders.list_active_orders()
            if not active_orders:
                return {"success": True, "command": command, "response": "Saat ini tidak ada order aktif."}
            lines = [f"*ORDER AKTIF ({len(active_orders)})*", ""]
            for o in active_orders:
                nama = f" ({o['display_name']})" if o.get("display_name") else ""
                lines.append(
                    f"• `{o['order_code']}` | {o['buyer_type']} | {o['phone_number']}{nama}\n"
                    f"  {o['items_text']} [{o['status']}]"
                )
            return {"success": True, "command": command, "response": "\n".join(lines)}

        if command == "HARGA":
            price = parse_price_input(parsed["raw_price"])
            if price is None:
                return {
                    "success": False,
                    "command": command,
                    "error_code": "INVALID_PRICE",
                    "response": "Format harga tidak valid. Contoh: HARGA PAHA 135000",
                }
            updated = self.products.update_price(parsed["code"], price, updated_by=admin_phone)
            if not updated:
                return {
                    "success": False,
                    "command": command,
                    "error_code": "PRODUCT_NOT_FOUND",
                    "response": f"Kode produk {parsed['code']} tidak ditemukan. Ketik DAFTAR untuk cek kode.",
                }
            return {
                "success": True,
                "command": command,
                "product": updated,
                "response": f"✅ Harga *{updated['code']}* ({updated['name']}) diubah menjadi *{format_rupiah(updated['price_per_kg'])}/kg*.",
            }

        if command == "STOK":
            try:
                updated = self.products.update_stock_status(
                    parsed["code"],
                    parsed["raw_status"],
                    updated_by=admin_phone,
                )
            except ValueError as err:
                return {"success": False, "command": command, "error_code": "INVALID_STATUS", "response": str(err)}
            if not updated:
                return {
                    "success": False,
                    "command": command,
                    "error_code": "PRODUCT_NOT_FOUND",
                    "response": f"Kode produk {parsed['code']} tidak ditemukan. Ketik DAFTAR untuk cek kode.",
                }
            icon, label = STOCK_DISPLAY.get(updated["stock_status"], ("", updated["stock_status"]))
            return {
                "success": True,
                "command": command,
                "product": updated,
                "response": f"✅ Status *{updated['code']}* diubah menjadi {icon} *{label}*.",
            }

        if command == "UPDATE":
            result = self.products.bulk_update(parsed["lines"], updated_by=admin_phone)
            updated_count = len(result["updated"])
            lines = [f"✅ Berhasil diperbarui (*{updated_count} produk*)."]
            if result["errors"]:
                lines.append("\nBaris gagal:")
                lines.extend(f"- {e}" for e in result["errors"])
            lines.append("\nKetik *DAFTAR* untuk cek semua produk & harga.")
            return {
                "success": updated_count > 0,
                "command": command,
                "updated_count": updated_count,
                "errors": result["errors"],
                "response": "\n".join(lines),
            }

        if command == "PROMO_SET":
            promo = self.promos.set_promo(parsed["content"], updated_by=admin_phone)
            return {
                "success": True,
                "command": command,
                "promo": promo,
                "response": f"✅ Promo aktif berhasil diperbarui:\n{promo['content']}",
            }

        if command == "PROMO_CLEAR":
            cleared = self.promos.clear_promo()
            msg = "✅ Promo aktif berhasil dimatikan." if cleared else "Tidak ada promo aktif saat ini."
            return {"success": True, "command": command, "response": msg}

        return None

    async def handle_admin_command(
        self,
        admin_phone: str,
        message: str,
    ) -> dict[str, Any]:
        normalized_admin = self.customer_service.normalize_phone_number(admin_phone)
        if not self.is_admin(normalized_admin):
            return {
                "success": False,
                "error_code": "UNAUTHORIZED_ADMIN",
                "response": "Nomor tidak terdaftar sebagai admin.",
            }

        parsed = self.parse_admin_command(message)
        command = parsed["command"]

        immediate = self._execute_catalog_or_promo_command(parsed, normalized_admin)
        if immediate is not None:
            return immediate

        if command == "UNKNOWN":
            return {
                "success": False,
                "command": "UNKNOWN",
                "response": f"Perintah tidak dikenali.\n\n{self.get_admin_help_text()}",
            }

        ref_code = parsed["ticket_code"]
        ticket, order = self._resolve_ticket_and_order(ref_code)

        if not ticket and not order:
            return {
                "success": False,
                "command": command,
                "error_code": "TICKET_NOT_FOUND",
                "response": f"Kode {ref_code} tidak ditemukan.",
            }

        if command == "CEK":
            lines = [f"*Info {ref_code}*"]
            if ticket:
                lines.append(f"- Status tiket: {ticket['status']}")
                lines.append(f"- Admin: {ticket.get('assigned_admin_phone') or '-'}")
                lines.append(f"- Ringkasan: {ticket.get('summary') or '-'}")
            if order:
                lines.append(f"- Kode Order: {order['order_code']} ({order['status']})")
                lines.append(f"- Pesanan: {order['items_text']}")
                if order.get("final_total") is not None:
                    lines.append(f"- Total Pasti: {format_rupiah(order['final_total'])}")
                if order.get("payment_status"):
                    pay_lbl = {"unpaid": "Belum Bayar", "paid": "Lunas (Transfer)", "cod": "COD"}.get(
                        order["payment_status"], order["payment_status"]
                    )
                    lines.append(f"- Pembayaran: {pay_lbl}")
            return {
                "success": True,
                "command": "CEK",
                "ticket": ticket,
                "order": order,
                "response": "\n".join(lines),
            }

        is_closed = (ticket and ticket["status"] == "closed") or (
            not ticket and order and order["status"] in ("completed", "cancelled")
        )
        if is_closed:
            return {
                "success": False,
                "command": command,
                "error_code": "TICKET_ALREADY_CLOSED",
                "response": f"Kode {ref_code} sudah ditutup.",
            }

        customer_id = ticket["customer_id"] if ticket else order["customer_id"]
        originating_session_id = (
            ticket.get("originating_session_id") if ticket else order.get("session_id")
        )
        ticket_id = ticket["id"] if ticket else None

        customer = repository.get_customer_by_id(customer_id)
        if not customer:
            return {
                "success": False,
                "command": command,
                "error_code": "CUSTOMER_NOT_FOUND",
                "response": f"Data pelanggan untuk {ref_code} tidak ditemukan.",
            }

        customer_phone = customer["phone_number"]
        customer_chat_id = customer.get("wa_chat_id")

        if command == "KONFIRMASI":
            if not order:
                return {
                    "success": False,
                    "command": command,
                    "error_code": "ORDER_NOT_FOUND",
                    "response": f"Kode {ref_code} tidak memiliki data order. Gunakan BALAS {ref_code} <pesan> untuk tiket biasa.",
                }
            subtotal = parse_price_input(parsed["raw_subtotal"])
            shipping = parse_price_input(parsed["raw_shipping"]) or 0
            if subtotal is None or subtotal <= 0:
                return {
                    "success": False,
                    "command": command,
                    "error_code": "INVALID_PRICE",
                    "response": f"Format harga tidak valid. Contoh: KONFIRMASI {order['order_code']} 195000 15000",
                }
            order = self.orders.confirm_order_pricing(
                order["order_code"],
                final_subtotal=subtotal,
                shipping_fee=shipping,
            )
            company = self.knowledge.get_company_info()
            bill_text = self.orders.format_payment_bill(order, company)
            send_result = await self._send_if_configured(
                target=customer_phone,
                message=bill_text,
                chat_id=customer_chat_id,
            )
            msg_status = "sent" if send_result.get("success") else "pending"
            self.message_service.save_message(
                customer_id=customer["id"],
                session_id=originating_session_id,
                ticket_id=ticket_id,
                direction="outbound",
                sender_type="system",
                sender_phone=normalized_admin,
                recipient_phone=customer_phone,
                message_type="notification",
                content=bill_text,
                status=msg_status,
            )
            if ticket_id is not None:
                repository.update_ticket_status(
                    ticket_id=ticket_id,
                    status="in_progress",
                    assigned_admin_phone=normalized_admin,
                )
            wa_note = (
                f"Tagihan terkirim ke {customer_phone}."
                if send_result.get("success")
                else "Catatan: pesan WA belum terkirim (provider belum aktif/gagal)."
            )
            return {
                "success": True,
                "command": command,
                "order": order,
                "bill_message": bill_text,
                "send_result": send_result,
                "response": (
                    f"✅ *{order['order_code']}* dikonfirmasi sebesar *{format_rupiah(order['final_total'])}*.\n"
                    f"{wa_note}"
                ),
            }

        if command in ("LUNAS", "COD"):
            if not order:
                return {
                    "success": False,
                    "command": command,
                    "error_code": "ORDER_NOT_FOUND",
                    "response": f"Kode {ref_code} tidak memiliki data order.",
                }
            pay_status = "paid" if command == "LUNAS" else "cod"
            order = self.orders.mark_order_payment(order["order_code"], pay_status)
            updated_ticket = None
            if ticket_id is not None:
                updated_ticket = repository.update_ticket_status(
                    ticket_id=ticket_id,
                    status="closed",
                    assigned_admin_phone=normalized_admin,
                )
            if pay_status == "paid":
                notice = (
                    f"✅ Pembayaran untuk pesanan *{order['order_code']}* sudah kami terima! Terima kasih banyak sudah berbelanja di *PD. Daging Sapi HE Bungsu*. 🙏\n"
                    "Ketik *MENU* kapan saja jika ingin cek harga atau pesan lagi ya."
                )
                label_done = "Lunas (Transfer)"
            else:
                notice = (
                    f"✅ Pesanan *{order['order_code']}* dicatat sebagai *Tunai/COD* dan selesai! Terima kasih sudah berbelanja di *PD. Daging Sapi HE Bungsu*. 🙏\n"
                    "Ketik *MENU* kapan saja jika ingin cek harga atau pesan lagi ya."
                )
                label_done = "COD"
            send_result = await self._send_if_configured(
                target=customer_phone,
                message=notice,
                chat_id=customer_chat_id,
            )
            msg_status = "sent" if send_result.get("success") else "pending"
            self.message_service.save_message(
                customer_id=customer["id"],
                session_id=originating_session_id,
                ticket_id=ticket_id,
                direction="outbound",
                sender_type="system",
                sender_phone=normalized_admin,
                recipient_phone=customer_phone,
                message_type="notification",
                content=notice,
                status=msg_status,
            )
            return {
                "success": True,
                "command": command,
                "ticket": updated_ticket,
                "order": order,
                "send_result": send_result,
                "response": f"✅ *{order['order_code']}* ditandai *{label_done}* & Selesai.",
            }

        if command == "BALAS":
            reply_text = parsed["reply_message"]
            send_result = await self._send_if_configured(
                target=customer_phone,
                message=reply_text,
                chat_id=customer_chat_id,
            )
            msg_status = "sent" if send_result.get("success") else "pending"
            self.message_service.save_message(
                customer_id=customer["id"],
                session_id=originating_session_id,
                ticket_id=ticket_id,
                direction="outbound",
                sender_type="admin",
                sender_phone=normalized_admin,
                recipient_phone=customer_phone,
                message_type="text",
                content=reply_text,
                status=msg_status,
            )
            updated_ticket = None
            if ticket_id is not None:
                updated_ticket = repository.update_ticket_status(
                    ticket_id=ticket_id,
                    status="in_progress",
                    assigned_admin_phone=normalized_admin,
                )
                repository.touch_ticket_activity(ticket_id, actor="admin")

            return {
                "success": True,
                "command": "BALAS",
                "ticket": updated_ticket,
                "order": order,
                "customer_phone": customer_phone,
                "forwarded_message": reply_text,
                "send_result": send_result,
                "response": f"✅ Balasan untuk {ref_code} dikirim ke {customer_phone}.",
            }

        if command == "SELESAI":
            updated_ticket = None
            if ticket_id is not None:
                updated_ticket = repository.update_ticket_status(
                    ticket_id=ticket_id,
                    status="closed",
                    assigned_admin_phone=normalized_admin,
                )
            if order:
                order = self.orders.update_order_status(order["order_code"], "completed")

            closing_thanks = self.builder.pick_variation(
                "thank_you",
                fallback="Terima kasih sudah berbelanja di *PD. Daging Sapi HE Bungsu*! 😊",
            )
            closing_notice = (
                f"{closing_thanks}\n"
                f"Pesanan/sesi *{ref_code}* sudah selesai. "
                "Ketik *MENU* kapan saja jika ingin cek harga atau pesan lagi ya."
            )
            send_result = await self._send_if_configured(
                target=customer_phone,
                message=closing_notice,
                chat_id=customer_chat_id,
            )
            msg_status = "sent" if send_result.get("success") else "pending"
            self.message_service.save_message(
                customer_id=customer["id"],
                session_id=originating_session_id,
                ticket_id=ticket_id,
                direction="outbound",
                sender_type="system",
                recipient_phone=customer_phone,
                message_type="notification",
                content=closing_notice,
                status=msg_status,
            )
            return {
                "success": True,
                "command": "SELESAI",
                "ticket": updated_ticket,
                "order": order,
                "customer_phone": customer_phone,
                "send_result": send_result,
                "response": f"✅ {ref_code} ditandai selesai.",
            }

        return {"success": False, "command": command, "response": "Perintah tidak dapat diproses."}
