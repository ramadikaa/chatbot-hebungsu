# IMPLEMENTATION PLAN
## WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

**Versi:** 2.0  
**Status:** Draft (Menunggu Data Asli Toko Sebelum Go-Live)  
**Target Biaya Operasional:** Rp0/bulan  
**Stack:** FastAPI + SQLite + WAHA (`NOWEB`) + Groq Free Tier + Docker Compose

---

## 1. Strategi Pengembangan

Proyek **tidak dibangun dari nol** — kita mengadaptasi template backend FastAPI + SQLite yang sudah memiliki fondasi webhook deduplikasi, session management, message history, retention, backup, AI fallback, dan admin relay.

Urutan pengerjaan dibagi menjadi **7 tahap ringan**:

| Tahap | Fokus | Hasil |
|---|---|---|
| 1 | Pembersihan Template & Config Baru | Nama, config, dan database lama dibersihkan; env WAHA & `AI_ENABLED` siap |
| 2 | Database Baru & Knowledge Base Statis | Tabel `products`, `orders`, `promos` + seed data contoh + JSON profil HE Bungsu |
| 3 | Abstraksi WhatsApp Provider (`WAHA` + `Fonnte`) | Endpoint `/webhook/waha` (HMAC-SHA512), `POST /api/sendText`, filter `fromMe`/`@g.us`/`@lid` |
| 4 | Katalog, Promo & Alur Order Eceran/B2B | Intent router menu 1–8, state machine order 4 langkah, kalkulasi estimasi awal |
| 5 | Perintah Admin Harian & Optimasi AI Ringan | `DAFTAR`, `HARGA`, `STOK`, `UPDATE`, `PROMO`, `ORDER`, `BALAS`, `CEK`, `SELESAI` + compact prompt AI |
| 6 | Docker Compose Lokal & Testing | Unit/integration test lulus + demo real lewat scan QR WAHA di lokal |
| 7 | Data Asli Toko & Go-Live | Ganti data contoh ke data asli HE Bungsu + pasang di PC standby / server + backup harian |

---

## 2. Rincian Per Tahap

### Tahap 1 — Pembersihan Template & Konfigurasi
- Update `app/main.py` dan `app/core/config.py`: ubah identitas ke **PD. Daging Sapi HE Bungsu**, tambahkan `whatsapp_provider` (`waha`|`fonnte`), `waha_base_url`, `waha_session`, `waha_api_key`, `waha_webhook_hmac_key`, `ai_enabled`, `ai_max_tokens=350`, `ai_history_limit=6`, `order_cutoff_hour=10`.
- Reset database lama (`data/chatbot.db` & `data/backups/`).
- Perbaiki ketidaksesuaian key `"id"` vs `"number"` pada menu utama.

### Tahap 2 — Database & Knowledge Base Statis
- Perbarui `app/database/schema.sql` untuk menambahkan `products`, `orders`, `promos` (plus kolom `wa_chat_id` opsional pada `customers`).
- Tambahkan script `scripts/seed_products.py` berisi data contoh 9 potongan daging (mudah diganti data asli).
- Buat ulang `knowledge/company.json`, `knowledge/bot_config.json`, dan `knowledge/faq.json` untuk konteks toko daging sapi pasar.
- Arsipkan/hapus file JSON lama travel agent (`packages.json`, `prices.json`, `schedules.json`, `facilities.json`, `catalogs.json`).
- Perbarui `app/database/retention.py` agar tidak pernah menghapus `products`, `orders`, dan `promos`.

### Tahap 3 — Integrasi WAHA (Sesuai Dokumentasi Resmi)
- Buat `app/services/whatsapp_service.py` berisi interface bersama, `WahaProvider`, dan `FonnteProvider` (memanfaatkan logika `fonnte_service.py`).
- Tambahkan route `POST /webhook/waha` pada `app/api/webhook.py`:
  - Validasi `X-Webhook-Hmac` (HMAC-SHA512 hex raw body) bila `WAHA_WEBHOOK_HMAC_KEY` diset.
  - Filter `event == "message"`, abaikan `fromMe == true`, `@g.us`, `@newsletter`.
  - Tangani format `chatId` `@c.us` maupun `@lid`.
- Pastikan `WebhookProcessor` menerima payload yang sudah dinormalisasi dari provider mana pun.

### Tahap 4 — Intent Router, Katalog, Promo & Order Flow
- Perbarui `app/routers/intent_router.py` untuk Menu **1–8** dan kata kunci daging/katalog/order/grosir/lokasi/bayar/promo/batal.
- Buat `app/services/product_service.py`, `app/services/promo_service.py`, dan `app/services/order_service.py`.
- Implementasi state machine 4 langkah di `ConversationService` menggunakan `sessions.flow_state` dan `sessions.context_json`.
- Implementasi deteksi jam buka / cut-off PO besok (`Asia/Jakarta`).

### Tahap 5 — Perintah Admin Harian & Optimasi AI
- Perluas `app/services/admin_service.py` untuk mendukung perintah:
  - Katalog: `DAFTAR`, `HARGA`, `STOK`, `UPDATE` (multi-baris).
  - Promo: `PROMO <isi>`, `PROMO HAPUS`.
  - Order/Tiket: `ORDER`, `BALAS`, `CEK`, `SELESAI` *(dukung baik kode `ORD-xxx` maupun `TKT-xxx`)*.
- Optimasi `app/services/ai_service.py`:
  - Ubah system prompt menjadi asisten **PD. Daging Sapi HE Bungsu**.
  - Kirim konteks JSON **compact** (tanpa `indent=2`): profil ringkas + daftar produk aktif + promo aktif + maks. 2 FAQ relevan.
  - Pangkas riwayat percakapan menjadi **4–6 pesan**, `max_tokens=350`, `temperature=0.2`.
  - Saat `RATE_LIMIT` / timeout / `AI_ENABLED=false`, fallback ke Menu 1–8 + arahan `ADMIN`.

### Tahap 6 — Docker Compose & Pengujian
- Buat `Dockerfile` untuk FastAPI dan `docker-compose.yml` berisi:
  - Service `waha` (`devlikeapro/waha`, `WHATSAPP_DEFAULT_ENGINE=NOWEB`, volume `./.sessions:/app/.sessions`, `WHATSAPP_HOOK_URL`, `WHATSAPP_HOOK_EVENTS=message`, `WHATSAPP_HOOK_HMAC_KEY`, `WAHA_API_KEY`, tanpa ekspos port 3000 ke publik).
  - Service `chatbot-api` (volume `./data:/app/data` dan `./knowledge:/app/knowledge`).
- Perbarui & tambahkan test `pytest` (intent router, product/promo service, order state machine, admin commands, WAHA webhook parsing/HMAC, AI fallback).
- Uji coba langsung scan QR WAHA & tes end-to-end 7 skenario chat di HP asli.

### Tahap 7 — Finalisasi Data Asli & Operasional
- Terima 5 data asli dari pemilik **PD. Daging Sapi HE Bungsu** (produk & harga, alamat & jam buka Lapak/Gudang, aturan cut-off PO/grosir, antar & bayar, nomor WA toko & admin).
- Jalankan di perangkat standby (laptop/PC/mini-PC toko atau VPS/Oracle Cloud bila tersedia).
- Jadwalkan backup harian `scripts/backup_database.py` + salin berkala ke luar perangkat.
- Evaluasi kuota AI & kestabilan setelah 2–4 minggu pemakaian nyata; bila transaksi sudah besar, siapkan opsi migrasi ke **Meta WhatsApp Cloud API (resmi)**.
