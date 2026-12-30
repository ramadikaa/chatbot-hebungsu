import asyncio
import hashlib
import uuid
from typing import Any

from app.core.logging import get_logger
from app.database import repository
from app.services.admin_service import AdminService
from app.services.conversation_service import ConversationService
from app.services.customer_service import CustomerService
from app.services.fonnte_service import FonnteService
from app.services.message_service import MessageService
from app.services.rate_limiter import OutboundGuard
from app.services.session_service import SessionService
from app.services.whatsapp_service import FonnteProvider, WhatsAppProvider

logger = get_logger("webhook_processor")


class WebhookProcessor:
    """Mengatur pemrosesan pesan masuk dari WAHA maupun Fonnte."""

    def __init__(
        self,
        customer_service: CustomerService,
        session_service: SessionService,
        message_service: MessageService,
        conversation_service: ConversationService,
        admin_service: AdminService | None = None,
        fonnte_service: FonnteService | None = None,
        whatsapp_provider: WhatsAppProvider | None = None,
        outbound_guard: OutboundGuard | None = None,
    ):
        self.customer_service = customer_service
        self.session_service = session_service
        self.message_service = message_service
        self.conversation_service = conversation_service
        self.fonnte_service = fonnte_service
        self.outbound_guard = outbound_guard or OutboundGuard()
        if whatsapp_provider is not None:
            self.whatsapp_provider: WhatsAppProvider | None = whatsapp_provider
        elif fonnte_service is not None:
            self.whatsapp_provider = FonnteProvider(fonnte_service)
        else:
            self.whatsapp_provider = None

        self.admin_service = admin_service or AdminService(
            customer_service=self.customer_service,
            message_service=self.message_service,
            whatsapp_provider=self.whatsapp_provider,
        )

    @staticmethod
    def _create_fingerprint(
        sender: str,
        message: str,
        provider_timestamp: str | None,
        provider_message_id: str | None,
    ) -> str:
        if provider_message_id:
            raw = f"wa:{provider_message_id}"
        elif provider_timestamp:
            raw = f"{sender}:{message}:{provider_timestamp}"
        else:
            raw = str(uuid.uuid4())
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    async def process_incoming_message(self, payload: dict[str, Any]) -> dict[str, Any]:
        sender = payload.get("sender")
        message = payload.get("message")
        chat_id = payload.get("chat_id")

        if not isinstance(sender, str) or not sender.strip():
            raise ValueError("Nomor pengirim tidak valid.")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("Isi pesan tidak valid.")

        normalized_sender = self.customer_service.normalize_phone_number(sender)
        message = message.strip()

        provider_message_id = payload.get("id") or payload.get("message_id")
        provider_inbox_id = payload.get("inboxid")
        provider_timestamp = payload.get("timestamp")

        if provider_timestamp is not None:
            provider_timestamp = str(provider_timestamp)
        if provider_message_id is not None:
            provider_message_id = str(provider_message_id)

        fingerprint = self._create_fingerprint(
            sender=normalized_sender,
            message=message,
            provider_timestamp=provider_timestamp,
            provider_message_id=provider_message_id,
        )

        # 1. Deduplikasi event webhook.
        processed = repository.register_processed_message(
            event_fingerprint=fingerprint,
            provider_event_id=provider_message_id,
        )
        if processed["is_duplicate"]:
            logger.info("Webhook duplikat diabaikan: sender=%s", normalized_sender)
            return {
                "success": True,
                "duplicate": True,
                "message": "Pesan sudah pernah diproses.",
                "processing_status": processed["processing_status"],
            }

        processed_id = processed["id"]
        inbound_message_id = None

        try:
            # 1b. Periksa perintah Admin terdaftar.
            if self.admin_service.is_admin(normalized_sender):
                admin_result = await self.admin_service.handle_admin_command(
                    admin_phone=normalized_sender,
                    message=message,
                )
                admin_reply = admin_result.get("response")
                if admin_reply and self.whatsapp_provider and self.whatsapp_provider.is_configured:
                    await self.whatsapp_provider.send_message(
                        target=normalized_sender,
                        message=admin_reply,
                        chat_id=chat_id,
                    )
                repository.update_processed_message_status(
                    processed_message_id=processed_id,
                    status="processed",
                )
                return {
                    "success": admin_result.get("success", True),
                    "duplicate": False,
                    "is_admin": True,
                    "command": admin_result.get("command"),
                    "response": admin_reply,
                    "message": "Perintah admin diproses.",
                }

            # 2. Ambil / buat customer dan simpan wa_chat_id jika ada.
            customer = self.customer_service.get_or_create_customer(
                phone_number=normalized_sender,
                display_name=payload.get("name"),
            )
            customer_id = customer["id"]
            if chat_id and chat_id != customer.get("wa_chat_id"):
                repository.update_customer_chat_id(customer_id, chat_id)
                customer["wa_chat_id"] = chat_id

            # 3. Ambil / buat session aktif.
            session = self.session_service.get_or_create_session(customer_id=customer_id)
            session_id = session["id"]

            # 4. Simpan pesan masuk.
            inbound_message = self.message_service.save_message(
                customer_id=customer_id,
                session_id=session_id,
                provider_message_id=provider_message_id,
                provider_inbox_id=provider_inbox_id,
                direction="inbound",
                sender_type="customer",
                sender_phone=normalized_sender,
                message_type="text",
                content=message,
                status="received",
                provider_timestamp=provider_timestamp,
            )
            inbound_message_id = inbound_message["id"]

            # 4b. Jika tiket/order aktif, hentikan bot & teruskan pesan/bukti transfer ke admin.
            active_ticket = self.admin_service.get_active_ticket(customer_id)
            if active_ticket is not None:
                await self.admin_service.forward_customer_message_to_admin(
                    ticket=active_ticket,
                    customer_phone=normalized_sender,
                    message=message,
                    media=payload.get("media"),
                    has_media=bool(payload.get("has_media")),
                )
                self.message_service.update_message_status(inbound_message_id, "processed")
                self.session_service.update_activity(session_id)
                repository.update_processed_message_status(processed_id, "processed")
                return {
                    "success": True,
                    "duplicate": False,
                    "customer_id": customer_id,
                    "session_id": session_id,
                    "inbound_message_id": inbound_message_id,
                    "handover_active": True,
                    "ticket_code": active_ticket["ticket_code"],
                    "response": None,
                    "message": "Pesan diteruskan ke admin (tiket aktif).",
                }

            # 4c. Proteksi anti-spam: batasi balasan otomatis per nomor per menit.
            if not self.outbound_guard.check_and_record(normalized_sender):
                logger.warning("Rate limit tercapai, balasan ditahan: sender=%s", normalized_sender)
                self.message_service.update_message_status(inbound_message_id, "ignored")
                repository.update_processed_message_status(processed_id, "ignored")
                return {
                    "success": True,
                    "duplicate": False,
                    "rate_limited": True,
                    "customer_id": customer_id,
                    "session_id": session_id,
                    "inbound_message_id": inbound_message_id,
                    "response": None,
                    "message": "Batas balasan per menit tercapai (anti-spam).",
                }

            # 5. Jika pelanggan kirim media (mis. bukti transfer) di luar tiket pause:
            if payload.get("has_media") and message == "[LAMPIRAN MEDIA]":
                latest_order = self.admin_service.orders.get_latest_active_order(customer_id)
                if latest_order is not None:
                    await self.admin_service.forward_order_media_to_admin(
                        order=latest_order,
                        customer_phone=normalized_sender,
                        message=message,
                        media=payload.get("media"),
                        has_media=True,
                    )
                    result = {
                        "intent": "ORDER_MEDIA_FORWARDED",
                        "source": "rule",
                        "response": (
                            f"Terima kasih! Bukti/lampiran untuk pesanan *{latest_order['order_code']}* "
                            "sudah kami teruskan ke admin. 🙏\n"
                            "_Ketik *8* jika ingin bicara langsung dengan admin._"
                        ),
                        "handover": False,
                    }
                else:
                    result = {
                        "intent": "MEDIA_NO_TICKET",
                        "source": "rule",
                        "response": (
                            "Terima kasih! Saat ini tidak ada pesanan aktif yang terbuka.\n"
                            "Jika ini bukti transfer atau pertanyaan khusus, ketik *8* (*ADMIN*) "
                            "agar langsung dibantu admin, atau ketik *MENU* untuk lihat layanan. 🙏"
                        ),
                        "handover": False,
                    }
            else:
                conversation_history = self.message_service.get_conversation_history(
                    customer_id=customer_id,
                    limit=6,
                    session_id=session_id,
                )

                # 6. Proses pesan melalui ConversationService (rule-based -> state -> AI).
                result = await self.conversation_service.process_message_async(
                    message,
                    conversation_history=conversation_history,
                    customer_id=customer_id,
                    customer_phone=normalized_sender,
                    display_name=customer.get("display_name"),
                    session_id=session_id,
                )
            if not isinstance(result, dict):
                raise ValueError("Format respons ConversationService tidak valid.")

            response = (result.get("response") or "").strip()
            if not response:
                raise ValueError("Chatbot tidak menghasilkan respons yang valid.")

            ticket_id = None
            outbound_sender_type = "bot"
            outbound_message_type = "text"

            # 6b. Handover / Notif Admin dari Order Eceran (tanpa pause), B2B (pause), atau ADMIN manual (pause).
            if result.get("handover") or result.get("intent") == "ADMIN":
                if result.get("order") and result.get("admin_notification"):
                    ticket_id = result["ticket"]["id"] if result.get("ticket") else None
                    await self.admin_service.notify_admins(result["admin_notification"])
                else:
                    handover = await self.admin_service.request_admin_handover(
                        customer_id=customer_id,
                        customer_phone=normalized_sender,
                        session_id=session_id,
                        summary=message,
                    )
                    response = handover["customer_response"]
                    ticket_id = handover["ticket"]["id"]
                outbound_sender_type = "system"
                outbound_message_type = "notification"
            elif result.get("admin_notification"):
                await self.admin_service.notify_admins(result["admin_notification"])

            # 7. Tandai pesan masuk selesai diproses.
            self.message_service.update_message_status(inbound_message_id, "processed")

            # 8. Simpan balasan keluar.
            outbound_message = self.message_service.save_message(
                customer_id=customer_id,
                session_id=session_id,
                ticket_id=ticket_id,
                direction="outbound",
                sender_type=outbound_sender_type,
                recipient_phone=normalized_sender,
                message_type=outbound_message_type,
                content=response,
                status="pending",
            )

            # 8b. Kirim balasan lewat provider aktif (WAHA atau Fonnte) dengan pacing alami.
            if self.whatsapp_provider is not None and self.whatsapp_provider.is_configured:
                global_wait = self.outbound_guard.reserve_global_wait()
                if global_wait > 0:
                    await asyncio.sleep(global_wait)

                target_chat = chat_id or customer.get("wa_chat_id")
                if target_chat:
                    await self.whatsapp_provider.start_typing(target_chat)
                try:
                    typing_delay = self.outbound_guard.compute_typing_delay(response)
                    if typing_delay > 0:
                        await asyncio.sleep(typing_delay)
                    send_result = await self.whatsapp_provider.send_message(
                        target=normalized_sender,
                        message=response,
                        chat_id=target_chat,
                    )
                finally:
                    if target_chat:
                        await self.whatsapp_provider.stop_typing(target_chat)

                if send_result.get("success"):
                    self.message_service.update_message_status(outbound_message["id"], "sent")
                else:
                    logger.warning(
                        "Balasan gagal dikirim: sender=%s code=%s",
                        normalized_sender,
                        send_result.get("error_code"),
                    )
                    self.message_service.update_message_status(
                        outbound_message["id"],
                        "failed",
                        error_detail=str(send_result.get("message") or send_result.get("error_code")),
                    )

            # 9. Update aktivitas sesi & status processed.
            self.session_service.update_activity(session_id)
            repository.update_processed_message_status(processed_id, "processed")

            return {
                "success": True,
                "duplicate": False,
                "customer_id": customer_id,
                "session_id": session_id,
                "inbound_message_id": inbound_message_id,
                "outbound_message_id": outbound_message["id"],
                "response": response,
                "message": "Pesan berhasil diproses.",
            }

        except Exception as error:
            logger.error("Gagal memproses webhook: sender=%s error=%s", normalized_sender, error)
            if inbound_message_id is not None:
                self.message_service.update_message_status(
                    inbound_message_id,
                    "failed",
                    error_detail=str(error),
                )
            repository.update_processed_message_status(
                processed_id,
                "failed",
                error_message=str(error),
            )
            raise
