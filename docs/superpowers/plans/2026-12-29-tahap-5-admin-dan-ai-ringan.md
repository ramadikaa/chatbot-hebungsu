# Tahap 5 — Perintah Admin Harian, Optimasi AI Hemat & Wiring Webhook Implementation Plan

> **For agentic workers:** Executing natively with TDD (red → green → verify).

**Goal:** Melengkapi seluruh perintah WhatsApp Admin harian (**`DAFTAR`, `HARGA`, `STOK`, `UPDATE`, `PROMO`, `PROMO HAPUS`, `ORDER`, `BALAS`, `CEK`, `SELESAI`, `BANTUAN`** untuk kode `ORD-xxx` & `TKT-xxx`), mengoptimalkan **AI Groq** agar hemat kuota gratis (compact JSON, maks. 2 FAQ, 6 riwayat, `max_tokens=350`, saklar `AI_ENABLED`), serta menyambungkan `WebhookProcessor` ke `whatsapp_provider` dan `customers.wa_chat_id`.

**Tech Stack:** Python 3.11, Groq SDK, SQLite, pytest.

**Spec:** [SRS_Chatbot.md](../../SRS_Chatbot.md) (§2.2, §3), [System-Architecture.md](../../System-Architecture.md) (§4), [Implementation-Plan.md](../../Implementation-Plan.md) (Tahap 5).

## Tasks
1. Perbarui `app/services/ai_service.py` (prompt HE Bungsu, compact JSON tanpa indentasi, produk + promo + 2 FAQ, `ai_enabled`, `ai_history_limit`, `ai_max_tokens`).
2. Perbarui `app/services/admin_service.py` (seluruh perintah harian katalog/promo/order/tiket mendukung `ORD-xxx` & `TKT-xxx`, kirim via `whatsapp_provider` & `wa_chat_id`).
3. Perbarui `app/services/webhook_processor.py` & `app/services/dependencies.py` (simpan `wa_chat_id`, teruskan state sesi ke `ConversationService`, notif order/B2B ke Admin, kirim via `whatsapp_provider`).
4. Tulis & jalankan test sinkron: `tests/test_ai_service.py`, `tests/test_admin_service.py`, dan regresi seluruh test sinkron Tahap 1–4.
