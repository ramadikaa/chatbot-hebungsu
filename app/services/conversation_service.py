from datetime import datetime
from typing import Any

from app.core.config import settings
from app.database import repository
from app.routers.intent_router import IntentRouter
from app.services.ai_service import AIService
from app.services.knowledge_service import KnowledgeService
from app.services.order_service import OrderService
from app.services.product_service import ProductService, format_timestamp_id
from app.services.promo_service import PromoService
from app.services.response_builder import (
    ResponseBuilder,
    get_waktu_label,
    is_after_order_cutoff,
    is_outside_business_hours,
    now_local,
)


ORDER_FLOW_STATES = {
    "order_items",
    "order_cut",
    "order_fulfillment",
    "order_delivery_address",
    "order_schedule",
    "order_confirm",
    "b2b_inquiry",
}


class ConversationService:
    """Mengatur seluruh alur percakapan rule-based, order 4 langkah, variasi alami, & AI fallback."""

    def __init__(
        self,
        knowledge_service: KnowledgeService | None = None,
        intent_router: IntentRouter | None = None,
        ai_service: AIService | None = None,
        product_service: ProductService | None = None,
        promo_service: PromoService | None = None,
        order_service: OrderService | None = None,
        response_builder: ResponseBuilder | None = None,
    ):
        self.knowledge = knowledge_service or KnowledgeService()
        self.router = intent_router or IntentRouter()
        self.ai = ai_service or AIService(knowledge_service=self.knowledge)
        self.products = product_service or ProductService()
        self.promos = promo_service or PromoService()
        self.orders = order_service or OrderService()
        self.builder = response_builder or ResponseBuilder(self.knowledge)

    def _msg(self, key: str, fallback: str = "") -> str:
        return self.knowledge.get_bot_config().get("messages", {}).get(key, fallback)

    def _build_menu_text(self) -> str:
        menu = self.knowledge.get_main_menu()
        lines = [self._msg("menu_prompt", "Ada yang bisa dibantu hari ini?\nSilakan pilih menu:"), ""]
        for item in menu:
            number = item.get("id") or item.get("number", "")
            label = item.get("label", item.get("title", ""))
            lines.append(f"{number}. {label}")
        footer = self._msg("menu_footer", "_Ketik angka (1–8) atau langsung tulis pertanyaan._")
        lines.extend(["", footer])
        return "\n".join(lines)

    def _outside_hours_banner(self, context: dict[str, Any], dt: datetime | None = None) -> str:
        company = self.knowledge.get_company_info()
        current = dt or now_local(company.get("timezone"))
        if not is_outside_business_hours(company, current):
            return ""
        open_time = company.get("business_hours_summary", {}).get("earliest_open", "05:00")
        return self.builder.pick_variation(
            "outside_hours",
            context=context,
            waktu=get_waktu_label(current),
            open_time=open_time,
        )

    def process_message(
        self,
        message: str,
        *,
        customer_id: int | None = None,
        customer_phone: str | None = None,
        display_name: str | None = None,
        session_id: int | None = None,
        flow_state: str | None = None,
        context: dict[str, Any] | None = None,
        now_dt: datetime | None = None,
    ) -> dict[str, Any]:
        """Memproses pesan rule-based & state machine order secara sinkron."""
        working_ctx: dict[str, Any] = dict(context) if context is not None else {}
        if session_id is not None and context is None:
            working_ctx = repository.get_session_context(session_id)
        if session_id is not None and flow_state is None:
            sess = repository.get_session_by_id(session_id)
            flow_state = sess.get("flow_state") if sess else None

        text = (message or "").strip()
        classification = self.router.classify(text)
        intent = classification["intent"]
        query = classification["query"]

        # 1. Perintah BATAL selalu keluar dari state pemesanan.
        if intent == "CANCEL":
            working_ctx.pop("order_draft", None)
            if session_id is not None:
                repository.update_session_state(
                    session_id,
                    current_intent="CANCEL",
                    flow_state=None,
                    context=working_ctx,
                )
            resp = self.builder.pick_variation(
                "order_cancelled",
                context=working_ctx,
                fallback="Baik, pengisian pesanan dibatalkan. Ketik *MENU* untuk mulai lagi.",
            )
            return self._pack(intent, "rule", query, resp, flow_state=None, context=working_ctx)

        # 2. Jika sedang di tengah alur order / B2B, tangani state machine lebih dulu.
        if flow_state in ORDER_FLOW_STATES and intent not in ("MENU", "HELP", "ADMIN"):
            return self._handle_active_flow(
                text=text,
                flow_state=flow_state,
                context=working_ctx,
                customer_id=customer_id,
                customer_phone=customer_phone,
                display_name=display_name,
                session_id=session_id,
                now_dt=now_dt,
            )

        # 3. Handler menu & intent rule-based.
        if intent in ("START", "MENU", "BACK"):
            greeting = self.builder.build_greeting(display_name, working_ctx, dt=now_dt)
            banner = self._outside_hours_banner(working_ctx, dt=now_dt)
            parts = [greeting]
            if banner:
                parts.append(banner)
            parts.append(self._build_menu_text())
            response = "\n\n".join(parts)
            source = "rule"
            new_state = None
        elif intent == "HELP":
            response = self._msg("help", self._build_menu_text())
            source = "rule"
            new_state = None
        elif intent == "THANKS":
            response = self.builder.pick_variation(
                "thank_you",
                context=working_ctx,
                fallback="Terima kasih sudah menghubungi *PD. Daging Sapi HE Bungsu*! 😊",
            )
            source = "rule"
            new_state = None
        elif intent == "CATALOG":
            intro = self.builder.pick_variation("catalog_intros", context=working_ctx, fallback="*KATALOG & HARGA HARI INI*")
            outro = self.builder.pick_variation("catalog_outros", context=working_ctx, fallback="Ketik *2* untuk pesan.")
            disclaimer = self.knowledge.get_company_info().get(
                "catalog_disclaimer",
                "Harga & berat timbangan asli dikonfirmasi admin saat pemesanan.",
            )
            response = self.products.format_catalog_text(intro=intro, outro=outro, disclaimer=disclaimer)
            if not response:
                response = self._msg("empty_catalog", "Saat ini daftar produk belum tersedia.")
            source = "rule"
            new_state = None
        elif intent == "PRODUCT_DETAIL":
            product = self.products.find_product_in_text(text)
            if product:
                response = self.products.format_product_detail(product)
            else:
                response = self.products.format_catalog_text()
            source = "rule"
            new_state = None
        elif intent == "ORDER":
            working_ctx["order_draft"] = {}
            new_state = "order_items"
            response = self._msg(
                "order_step_1_items",
                "*[1/4]* Mau pesan daging apa & berapa kg?",
            )
            active_promo = self.promos.get_active_promo()
            if active_promo:
                response += (
                    f"\n\n🎉 _Promo aktif: {active_promo['content']}_\n"
                    "_(Boleh ketik *Ambil promo* kalau mau pesan promo di atas.)_"
                )
            source = "rule"
        elif intent == "B2B":
            new_state = "b2b_inquiry"
            response = self._msg(
                "b2b_prompt",
                "Boleh info singkat: jenis usaha, bagian daging & estimasi kg, serta frekuensi kebutuhan?",
            )
            source = "rule"
        elif intent == "LOCATION":
            response = self._handle_location()
            source = "rule"
            new_state = None
        elif intent == "PAYMENT":
            response = self._handle_payment()
            source = "rule"
            new_state = None
        elif intent == "PROMO":
            response = self._handle_promo(working_ctx)
            source = "rule"
            new_state = None
        elif intent == "AI_QA":
            response = self._msg(
                "ai_qa_prompt",
                "Silakan tulis pertanyaan Anda seputar potongan daging atau masakan.",
            )
            source = "rule"
            new_state = None
        elif intent == "FAQ":
            faqs = self.knowledge.search_faq(text)
            if faqs:
                response = f"{faqs[0]['answer']}\n\nAda hal lain yang mau ditanyakan?"
            else:
                response = self.builder.pick_variation("fallback", context=working_ctx)
            source = "rule"
            new_state = None
        elif intent == "ADMIN":
            response = self.builder.pick_variation(
                "admin_handover",
                context=working_ctx,
                fallback="Baik, permintaan Anda kami teruskan ke admin ({ticket_code}).",
                ticket_code="T-PENDING",
            )
            source = "rule"
            new_state = None
        else:
            # Cek apakah user menyebut nama produk bebas ("ada tetelan?")
            product = self.products.find_product_in_text(text)
            if product:
                response = self.products.format_product_detail(product)
                intent = "PRODUCT_DETAIL"
                source = "rule"
            else:
                response = self.builder.pick_variation(
                    "fallback",
                    context=working_ctx,
                    fallback="Maaf, saya belum memahami pesan Anda. Ketik *MENU* untuk lihat pilihan.",
                )
                source = "fallback"
            new_state = None

        if session_id is not None:
            repository.update_session_state(
                session_id,
                current_intent=intent,
                flow_state=new_state,
                context=working_ctx,
            )

        return self._pack(
            intent,
            source,
            query,
            response,
            flow_state=new_state,
            context=working_ctx,
            handover=(intent == "ADMIN"),
        )

    async def process_message_async(
        self,
        message: str,
        conversation_history: list[dict[str, str]] | None = None,
        *,
        customer_id: int | None = None,
        customer_phone: str | None = None,
        display_name: str | None = None,
        session_id: int | None = None,
        flow_state: str | None = None,
        context: dict[str, Any] | None = None,
        now_dt: datetime | None = None,
    ) -> dict[str, Any]:
        """Rule-based & state machine duluan; AI hanya dipanggil untuk UNKNOWN."""
        sync_result = self.process_message(
            message,
            customer_id=customer_id,
            customer_phone=customer_phone,
            display_name=display_name,
            session_id=session_id,
            flow_state=flow_state,
            context=context,
            now_dt=now_dt,
        )

        # Jika sudah ditangani rule-based / state machine, AI tidak dipanggil (0 token!).
        if sync_result["intent"] != "UNKNOWN":
            return sync_result

        if not settings.ai_enabled:
            return {
                **sync_result,
                "source": "fallback",
                "response": self._msg("ai_unavailable", sync_result["response"]),
            }

        ai_result = await self.ai.generate_response(
            user_message=sync_result["query"],
            conversation_history=conversation_history,
        )
        if ai_result.get("success") and ai_result.get("response"):
            return {
                **sync_result,
                "source": "ai",
                "response": ai_result["response"],
                "error_code": None,
            }

        return {
            **sync_result,
            "source": "fallback",
            "response": self._msg("ai_unavailable", sync_result["response"]),
            "error_code": ai_result.get("error_code"),
        }

    # ---------------------------------------------------------
    # STATE MACHINE ORDER 4 LANGKAH & B2B
    # ---------------------------------------------------------

    def _handle_active_flow(
        self,
        *,
        text: str,
        flow_state: str,
        context: dict[str, Any],
        customer_id: int | None,
        customer_phone: str | None,
        display_name: str | None,
        session_id: int | None,
        now_dt: datetime | None,
    ) -> dict[str, Any]:
        draft = context.setdefault("order_draft", {})
        company = self.knowledge.get_company_info()

        if flow_state == "order_items":
            active_promo = self.promos.get_active_promo()
            lower_text = text.lower().strip()
            if active_promo and lower_text in ("ambil promo", "promo", "pesan promo", "mau promo", "paket promo"):
                draft["items_text"] = f"Promo: {active_promo['content']}"
                draft["estimated_total"] = None
                draft["items_parsed"] = []
            else:
                draft["items_text"] = text
                estimated, parsed = self.products.estimate_items_total(text)
                draft["estimated_total"] = estimated
                draft["items_parsed"] = parsed
            new_state = "order_cut"
            response = self._msg("order_step_2_cut", "*[2/4]* Ada permintaan potong atau giling?")
            return self._finish_flow(session_id, "ORDER", new_state, context, response)

        if flow_state == "order_cut":
            draft["cut_notes"] = text
            new_state = "order_fulfillment"
            response = self._msg("order_step_3_fulfillment", "*[3/4]* Pilih: 1. Lapak, 2. Gudang, 3. Diantar.")
            return self._finish_flow(session_id, "ORDER", new_state, context, response)

        if flow_state == "order_fulfillment":
            lower = text.lower()
            if lower.startswith("1") or "lapak" in lower or "pasar" in lower:
                draft["fulfillment_method"] = "lapak"
                draft["delivery_address"] = None
            elif lower.startswith("2") or "gudang" in lower:
                draft["fulfillment_method"] = "warehouse"
                draft["delivery_address"] = None
            elif lower.startswith("3") or "antar" in lower or "kirim" in lower or "ojol" in lower:
                draft["fulfillment_method"] = "delivery"
                addr = text.lstrip("3").lstrip(".,:- ").strip()
                if len(addr) < 5 or addr.lower() in ("antar", "diantar", "kirim", "ojol"):
                    return self._finish_flow(
                        session_id,
                        "ORDER",
                        "order_delivery_address",
                        context,
                        self._msg(
                            "order_delivery_address_prompt",
                            "Boleh tulis alamat lengkap & patokannya untuk pengiriman?",
                        ),
                    )
                draft["delivery_address"] = addr
            else:
                return self._finish_flow(
                    session_id,
                    "ORDER",
                    "order_fulfillment",
                    context,
                    "Pilih angka *1* (Lapak Pasar), *2* (Gudang), atau *3* (Diantar + alamat).",
                )

            return self._ask_schedule(session_id, context, company, now_dt)

        if flow_state == "order_delivery_address":
            draft["delivery_address"] = text
            return self._ask_schedule(session_id, context, company, now_dt)

        if flow_state == "order_schedule":
            lower = text.lower()
            after_cutoff = is_after_order_cutoff(company, now_dt)
            if "besok" in lower or lower.startswith("2") or after_cutoff:
                draft["schedule_type"] = "tomorrow"
            elif "hari ini" in lower or lower.startswith("1"):
                draft["schedule_type"] = "today"
            else:
                draft["schedule_type"] = "tomorrow" if after_cutoff else "today"
            draft["schedule_note"] = text

            active_promo = self.promos.get_active_promo()
            promo_text = active_promo["content"] if active_promo else None
            summary = self.orders.format_order_summary(draft, active_promo=promo_text)
            hint = self._msg(
                "order_confirm_hint",
                "Sudah benar? Balas *YA* untuk kirim ke admin, *UBAH*, atau *BATAL*.",
            )
            return self._finish_flow(
                session_id,
                "ORDER",
                "order_confirm",
                context,
                f"{summary}\n\n{hint}",
            )

        if flow_state == "order_confirm":
            lower = text.lower()
            if lower in ("ubah", "ganti", "edit", "ulangi"):
                context["order_draft"] = {}
                return self._finish_flow(
                    session_id,
                    "ORDER",
                    "order_items",
                    context,
                    self._msg("order_step_1_items", "*[1/4]* Mau pesan daging apa & berapa kg?"),
                )

            if lower in ("ya", "iya", "ok", "oke", "yes", "benar", "betul", "lanjut", "kirim"):
                order = None
                ticket = None
                admin_notif = None
                order_code = "O-PENDING"
                if customer_id is not None:
                    created = self.orders.create_order(
                        customer_id=customer_id,
                        session_id=session_id,
                        items_text=draft.get("items_text", "-"),
                        items_parsed=draft.get("items_parsed"),
                        cut_notes=draft.get("cut_notes"),
                        fulfillment_method=draft.get("fulfillment_method", "lapak"),
                        delivery_address=draft.get("delivery_address"),
                        schedule_type=draft.get("schedule_type", "tomorrow"),
                        schedule_note=draft.get("schedule_note"),
                        estimated_total=draft.get("estimated_total"),
                        buyer_type="retail",
                        create_ticket=False,
                    )
                    order = created["order"]
                    ticket = created["ticket"]
                    order_code = order["order_code"]
                    active_promo = self.promos.get_active_promo()
                    promo_text = active_promo["content"] if active_promo else None
                    admin_notif = self.orders.format_admin_order_notification(
                        order,
                        customer_phone or "-",
                        display_name,
                        active_promo=promo_text,
                    )

                context.pop("order_draft", None)
                head = self.builder.pick_variation(
                    "order_confirmed",
                    context=context,
                    fallback="✅ Pesanan dicatat! *Kode: {order_code}*",
                    order_code=order_code,
                )
                note = self._msg(
                    "order_submitted_note",
                    "Ringkasan sudah kami kirim ke admin. Mohon tunggu konfirmasi stok aktual, timbangan, ongkir & cara bayar di chat ini.",
                )
                extra_tip = (
                    "\n\n_Mau nambah barang atau cek harga lagi? Ketik *1* / *2* kapan saja._ "
                    "_Kirim bukti transfer langsung ke chat ini, atau ketik *8* jika perlu bicara dengan admin._"
                )
                response = f"{head}\n\n{note}{extra_tip}"
                if session_id is not None:
                    repository.update_session_state(
                        session_id,
                        current_intent="ORDER_CONFIRMED",
                        flow_state=None,
                        context=context,
                    )
                return self._pack(
                    "ORDER_CONFIRMED",
                    "rule",
                    lower,
                    response,
                    flow_state=None,
                    context=context,
                    handover=True,
                    order=order,
                    ticket=ticket,
                    admin_notification=admin_notif,
                )

            return self._finish_flow(
                session_id,
                "ORDER",
                "order_confirm",
                context,
                self._msg(
                    "order_confirm_hint",
                    "Sudah benar? Balas *YA* untuk kirim ke admin, *UBAH*, atau *BATAL*.",
                ),
            )

        # b2b_inquiry
        order = None
        ticket = None
        admin_notif = None
        ticket_code = "T-PENDING"
        if customer_id is not None:
            created = self.orders.create_order(
                customer_id=customer_id,
                session_id=session_id,
                items_text=text,
                fulfillment_method="delivery",
                schedule_type="tomorrow",
                buyer_type="b2b",
                summary_override=f"Permintaan usaha/grosir: {text}",
            )
            order = created["order"]
            ticket = created["ticket"]
            ticket_code = ticket["ticket_code"]
            admin_notif = self.orders.format_admin_order_notification(
                order,
                customer_phone or "-",
                display_name,
            )

        response = self.builder.pick_variation(
            "b2b_submitted",
            context=context,
            fallback="Terima kasih! Permintaan usaha Anda sudah diteruskan ke admin (*{ticket_code}*).",
            ticket_code=ticket_code,
        )
        if session_id is not None:
            repository.update_session_state(
                session_id,
                current_intent="B2B_SUBMITTED",
                flow_state=None,
                context=context,
            )
        return self._pack(
            "B2B_SUBMITTED",
            "rule",
            text.lower(),
            response,
            flow_state=None,
            context=context,
            handover=True,
            order=order,
            ticket=ticket,
            admin_notification=admin_notif,
        )

    def _ask_schedule(
        self,
        session_id: int | None,
        context: dict[str, Any],
        company: dict[str, Any],
        now_dt: datetime | None,
    ) -> dict[str, Any]:
        cutoff_hour = company.get("order_policy", {}).get(
            "same_day_cutoff_hour",
            settings.order_cutoff_hour,
        )
        if is_after_order_cutoff(company, now_dt):
            prompt = self._msg(
                "order_step_4_after_cutoff",
                "*[4/4]* Sudah lewat batas jam pesan hari ini (*{cutoff_hour}:00 WIB*), pesanan masuk *PO Besok* ya.",
            ).format(cutoff_hour=cutoff_hour)
        else:
            prompt = self._msg(
                "order_step_4_schedule",
                "*[4/4]* Untuk kapan? 1. Hari ini, 2. Besok (Pre-Order).",
            )
        return self._finish_flow(session_id, "ORDER", "order_schedule", context, prompt)

    def _finish_flow(
        self,
        session_id: int | None,
        intent: str,
        flow_state: str | None,
        context: dict[str, Any],
        response: str,
    ) -> dict[str, Any]:
        if session_id is not None:
            repository.update_session_state(
                session_id,
                current_intent=intent,
                flow_state=flow_state,
                context=context,
            )
        return self._pack(intent, "rule", "", response, flow_state=flow_state, context=context)

    # ---------------------------------------------------------
    # STATIC INFO & PROMO HANDLERS
    # ---------------------------------------------------------

    def _handle_location(self) -> str:
        company = self.knowledge.get_company_info()
        locs = company.get("locations", {})
        lapak = locs.get("lapak", {})
        warehouse = locs.get("warehouse", {})
        return (
            "*LOKASI & JAM BUKA*\n"
            f"📍 *{lapak.get('label', 'Lapak Pasar')}:* {lapak.get('address', '-')}\n"
            f"Buka: {lapak.get('open', '-')} – {lapak.get('close', '-')} WIB\n\n"
            f"📍 *{warehouse.get('label', 'Gudang')}:* {warehouse.get('address', '-')}\n"
            f"Buka: {warehouse.get('open', '-')} – {warehouse.get('close', '-')} WIB\n\n"
            f"_{warehouse.get('notes', 'Ambil di gudang mohon konfirmasi admin dulu.')}_"
        )

    def _handle_payment(self) -> str:
        company = self.knowledge.get_company_info()
        policy = company.get("order_policy", {})
        delivery = company.get("delivery", {})
        methods = ", ".join(m.get("method", "") for m in company.get("payment_methods", []) if m.get("method"))
        cutoff = policy.get("same_day_cutoff_hour", settings.order_cutoff_hour)
        return (
            "*CARA PESAN, ANTAR & BAYAR*\n"
            "• Pesan via chat (ketik *2* atau *3*), lalu admin konfirmasi stok & berat asli.\n"
            f"• Serah terima: Lapak Pasar, Gudang, atau Antar ({delivery.get('method', 'ojol/kurir lokal')}; ongkir sesuai jarak).\n"
            f"• Bayar: {methods or 'Transfer Bank, QRIS, Tunai/COD'}.\n"
            f"• Batas pesan hari ini: jam *{cutoff:02d}:00 WIB* (lewat itu masuk PO besok).\n"
            f"• _{policy.get('dp_policy', '')}_"
        )

    def _handle_promo(self, context: dict[str, Any]) -> str:
        promo = self.promos.get_active_promo()
        if not promo:
            return self.builder.pick_variation(
                "promo_empty",
                context=context,
                fallback="Saat ini belum ada promo khusus hari ini. Cek katalog di menu *1* ya!",
            )
        intro = self.builder.pick_variation("promo_intros", context=context, fallback="*PROMO HARI INI* 🎉")
        updated = format_timestamp_id(promo.get("updated_at"))
        return (
            f"{intro}\n"
            f"{promo['content']}\n\n"
            f"_Update: {updated}_\n"
            "Mau sekalian pesan? Ketik *2* ya!"
        )

    @staticmethod
    def _pack(
        intent: str,
        source: str,
        query: str,
        response: str,
        *,
        flow_state: str | None = None,
        context: dict[str, Any] | None = None,
        handover: bool = False,
        order: dict[str, Any] | None = None,
        ticket: dict[str, Any] | None = None,
        admin_notification: str | None = None,
    ) -> dict[str, Any]:
        return {
            "intent": intent,
            "source": source,
            "query": query,
            "response": response,
            "flow_state": flow_state,
            "context": context or {},
            "handover": handover,
            "order": order,
            "ticket": ticket,
            "admin_notification": admin_notification,
        }
