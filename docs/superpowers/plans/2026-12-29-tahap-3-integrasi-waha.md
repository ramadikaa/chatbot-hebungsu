# Tahap 3 — Integrasi WAHA & Abstraksi WhatsApp Provider Implementation Plan

> **For agentic workers:** Executing natively with TDD (red → green → verify).

**Goal:** Menambahkan integrasi **WAHA (`NOWEB`)** sesuai dokumentasi resmi (`waha.devlike.pro`) di balik abstraksi `WhatsAppProvider` sehingga **WAHA** (utama) dan **Fonnte** (cadangan) dapat dipilih lewat `WHATSAPP_PROVIDER` tanpa mengubah logika bisnis chatbot.

**Tech Stack:** Python 3.11, FastAPI, httpx, HMAC-SHA512, pytest.

**Spec:** [System-Architecture.md](../../System-Architecture.md) (§3), [Implementation-Plan.md](../../Implementation-Plan.md) (Tahap 3), [Conversation-Flow.md](../../Conversation-Flow.md) (§5 typing indicator).

## Global Constraints
- Tidak mengubah `app/.env` asli user.
- Tidak memerlukan nomor WA asli / Docker aktif untuk unit test Tahap 3.
- Mempertahankan `POST /webhook/fonnte` dan `FonnteService` tetap kompatibel sebagai cadangan.
- Endpoint WAHA: `POST /api/sendText`, `POST /api/startTyping`, `POST /api/stopTyping` dengan header `X-Api-Key`.
- Verifikasi webhook WAHA: header `X-Webhook-Hmac` (HMAC-SHA512 hex atas raw request body).
- Filter wajib: abaikan event selain `"message"`, `fromMe == true`, `@g.us`, `@newsletter`, `status@broadcast`, dan pesan kosong.
- Dukungan `@lid`: simpan `chat_id` utuh untuk balasan dan cari nomor telepon bila tersedia di `senderPn` / `remoteJidAlt`.

## Tasks
1. **Task 1:** Buat `app/services/whatsapp_service.py` (helper pure sync: `verify_waha_hmac`, `format_waha_chat_id`, `normalize_waha_event`, `WahaProvider`, `FonnteProvider`, `get_whatsapp_provider`) + unit test `tests/test_whatsapp_service.py`.
2. **Task 2:** Tambahkan route `POST /webhook/waha` di `app/api/webhook.py` dengan verifikasi HMAC-SHA512, JSON parsing aman, filter event, dan teruskan ke `webhook_processor.process_incoming_message`.
3. **Task 3:** Daftarkan `whatsapp_provider` di `app/services/dependencies.py` (kompatibel penuh dengan `fonnte_service` yang ada).
