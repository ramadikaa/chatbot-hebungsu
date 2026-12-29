# Tahap 4 — Intent Router, Katalog, Promo, Variasi & Order Flow Implementation Plan

> **For agentic workers:** Executing natively with TDD (red → green → verify).

**Goal:** Membangun seluruh otak percakapan **PD. Daging Sapi HE Bungsu** (Menu 1–8, katalog harian dari SQLite, promo, variasi respons alami 0 token AI, alur order eceran 4 langkah + PO besok, permintaan usaha/B2B, info lokasi & bayar, dan deteksi luar jam buka).

**Tech Stack:** Python 3.11, SQLite, Pydantic Settings, pytest.

**Spec:** [Conversation-Flow.md](../../Conversation-Flow.md), [Database-Design.md](../../Database-Design.md), [knowledge/bot_config.json](../../../knowledge/bot_config.json), [knowledge/company.json](../../../knowledge/company.json), [knowledge/faq.json](../../../knowledge/faq.json).

## Tasks
1. Tambahkan helper `update_session_state` & `update_customer_chat_id` di `app/database/repository.py`.
2. Buat `app/services/product_service.py` (katalog, format 🟢/🟡/🔴 + timestamp, pencarian produk, estimasi total, CRUD harga/stok/bulk update untuk Tahap 5).
3. Buat `app/services/promo_service.py` (`get_active_promo`, `set_promo`, `clear_promo`).
4. Buat `app/services/order_service.py` (buat/ambil/list/update order `ORD-xxx` terhubung ke `admin_tickets`, format ringkasan & notif admin).
5. Buat `app/services/response_builder.py` (bank variasi anti-repeat, sapaan waktu WIB + nama WA, deteksi luar jam buka).
6. Perbarui `app/routers/intent_router.py` ke Menu 1–8 & kata kunci toko daging sapi.
7. Perbarui `app/services/conversation_service.py` dengan seluruh handler + state machine order 4 langkah + `b2b_inquiry`.
8. Tulis & jalankan test sinkron lengkap: `tests/test_intent_router.py`, `tests/test_product_promo_order.py`, `tests/test_conversation_service.py`.
