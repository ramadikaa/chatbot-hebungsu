# SYSTEM ARCHITECTURE
## WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

**Versi:** 2.0  
**Status:** Draft  
**Platform:** WhatsApp  
**Backend:** Python – FastAPI (Modular Monolith)  
**WhatsApp Gateway (Utama):** WAHA (`devlikeapro/waha`, Engine `NOWEB`)  
**WhatsApp Gateway (Cadangan):** Fonnte (melalui abstraksi `WhatsAppProvider`)  
**AI Model (Fallback Ringan):** Groq Free Tier – `qwen/qwen3.8-27b`  
**Database Operasional & Dinamis:** SQLite (`data/chatbot.db`)  
**Knowledge Base Statis:** JSON (`knowledge/*.json`)  
**Deployment:** Docker Compose (1 PC/Laptop standby atau Oracle Cloud Always Free ARM)

---

## 1. Gambaran Umum Arsitektur

Sistem mempertahankan pola **Modular Monolith** dari template sebelumnya — seluruh logika backend berada dalam satu aplikasi FastAPI, didampingi container **WAHA (`NOWEB`)** di jaringan internal Docker.

Tiga pilar pemrosesan pesan:
1. **Rule-Based Engine (Utama — 0 Token AI):** Menangani sapaan, menu 1–8, katalog harian, promo, lokasi/jam buka, cara bayar/antar, state pencatatan pesanan (1/4–4/4), dan seluruh perintah admin.
2. **AI Fallback Ringan (Cadangan):** Hanya dipanggil untuk pertanyaan bebas di luar aturan (misalnya rekomendasi potongan daging untuk masakan tertentu), dengan konteks JSON ringkas tanpa indentasi agar hemat kuota gratis Groq.
3. **Admin WhatsApp Relay:** Mengalihkan chat ke WA pribadi admin saat ada pesanan baru (`ORD-xxx`), permintaan usaha/grosir (`TKT-xxx`), atau permintaan manual (`ADMIN`), sambil menghentikan balasan bot otomatis hingga admin mengetik `SELESAI`.

---

## 2. High-Level Architecture (Docker Compose 1 Server)

```text
           PELANGGAN (WA)          ADMIN (WA Pribadi)
                 \                        /
                  \                      /
                   v                    v
            +----------------------------------+
            |     WAHA Container (NOWEB)       |
            |  - Engine WebSocket (tanpa Chrome)|
            |  - Volume: .sessions:/app/.sessions|
            |  - Auth: X-Api-Key & HMAC-SHA512 |
            |  - Port 3000 (INTERNAL ONLY!)    |
            +----------------+-----------------+
                             |
             POST /webhook/waha  |  POST /api/sendText
             (X-Webhook-Hmac)    |  (X-Api-Key)
                             v
            +----------------------------------+
            |   FASTAPI BACKEND (chatbot-api)  |
            |  1. Webhook & Deduplication      |
            |  2. Admin Whitelist Router       |
            |  3. Active Ticket Check (Pause)  |
            |  4. Active Order Flow State      |
            |  5. Intent Router (Rule-Based)   |
            |  6. Lightweight AI Service       |
            |  7. WhatsApp Provider Adapter    |
            +--------+-----------+-------------+
                     |           |
          +----------+           +--------------+
          v                                     v
   +---------------+                   +------------------+
   | SQLite DB     |                   | Groq API (Free)  |
   | customers     |                   | Only on UNKNOWN  |
   | sessions      |                   | Compact Context  |
   | messages      |                   | max_tokens=350   |
   | admin_tickets |                   +------------------+
   | processed_msg |
   | products      |   +-------------------------------+
   | orders        |   | JSON Knowledge Base (Statis)  |
   | promos        |   | company, bot_config, faq      |
   +---------------+   +-------------------------------+
```

---

## 3. Spesifikasi Integrasi WAHA (Sesuai Dokumentasi Resmi `waha.devlike.pro`)

| Komponen | Konfigurasi / Format |
|---|---|
| Docker Image | `devlikeapro/waha` |
| Engine | `WHATSAPP_DEFAULT_ENGINE=NOWEB` *(WebSocket ringan, tanpa Chromium, hemat RAM 1–2 GB)* |
| Persistensi Sesi | Mount volume `./.sessions:/app/.sessions` agar scan QR tidak hilang saat restart |
| Outbound API | `POST http://waha:3000/api/sendText` dengan header `X-Api-Key: <WAHA_API_KEY>` |
| Body `sendText` | `{ "session": "default", "chatId": "6281234567890@c.us", "text": "..." }` |
| Webhook Env | `WHATSAPP_HOOK_URL=http://chatbot-api:8000/webhook/waha`, `WHATSAPP_HOOK_EVENTS=message` |
| Verifikasi Webhook | `WHATSAPP_HOOK_HMAC_KEY=<secret>` → validasi header `X-Webhook-Hmac` (HMAC-SHA512 hex atas raw request body) |
| Struktur Inbound | `{ "event": "message", "session": "default", "engine": "NOWEB", "payload": { "id", "timestamp", "from", "to", "chatId", "body", "fromMe", "hasMedia" } }` |

### Filter & Edge Case Penting WAHA
1. Abaikan event selain `event == "message"`.
2. Abaikan pesan keluar sendiri (`payload.fromMe == true`).
3. Abaikan pesan grup (`@g.us`) dan saluran/newsletter (`@newsletter`).
4. Abaikan atau tanggapi sopan pesan media tanpa teks (`body` kosong & `hasMedia == true`).
5. **Penanganan `@lid`:** WhatsApp modern kadang mengirim `from`/`chatId` dalam format `@lid` (bukan `@c.us`). Adapter harus menyimpan `chat_id` pengirim secara utuh untuk membalas kembali dan menormalisasi nomor jika tersedia di field kontak/`@c.us`.

### Abstraksi Provider WhatsApp
Buat interface ringan di `app/services/whatsapp_service.py`:
- `WahaProvider` *(utama)*
- `FonnteProvider` *(adapter dari `fonnte_service.py` lama)*
- Dipilih lewat env `WHATSAPP_PROVIDER=waha|fonnte`. Dengan demikian migrasi ke **Meta WhatsApp Cloud API** di masa depan hanya menambah 1 adapter tanpa mengubah logika bisnis.

---

## 4. Strategi AI Ringan & Gratis (Groq Free Tier)

Berdasarkan batas **Groq Free Tier** (`qwen/qwen3.8-27b`: ±10 RPM, 100 RPD, 8.000 TPM, 200.000 TPD):

| Aspek | Template Lama (Boros) | HE Bungsu v2.0 (Hemat) |
|---|---|---|
| Kapan AI dipanggil | Setiap intent `UNKNOWN` | Hanya pertanyaan bebas setelah gagal filter menu, perintah, kata kunci produk, & state order |
| Format konteks JSON | `indent=2` (banyak spasi/token) + semua detail paket/jadwal/fasilitas | JSON **compact** (`separators=(",", ":")`), hanya ringkasan produk aktif + promo aktif + jam buka + maks. 2 FAQ relevan |
| Riwayat chat dikirim | 10 pesan terakhir | **4–6 pesan terakhir** |
| `max_tokens` output | 700 token | **350 token** (cukup padat & natural untuk WhatsApp) |
| Saat kuota habis | Pesan error generik | Fallback sopan + tampilkan Menu 1–8 / arahan ketik `8` (`ADMIN`) |
| Saklar darurat | Tidak ada | `AI_ENABLED=true|false` (bisa dimatikan kapan saja, bot tetap jalan 100% rule-based) |

Estimasi konsumsi per panggilan AI: **±500–800 input token + ±150 output token** → dengan jatah 100 request/hari (dan mayoritas chat tidak memakai AI), penggunaan untuk toko daging lokal **sangat aman di tier gratis Rp0/bulan**.

---

## 5. Strategi Hosting & Biaya Rp0/bulan

1. **Utama (Tahap Pengembangan & Demo / Toko Standby):**
   - Docker Compose di **laptop/PC lokal** (atau mini-PC/STB Armbian yang nyala selama jam operasional toko).
   - Komunikasi `WAHA <-> FastAPI` murni internal Docker (tidak butuh tunnel atau kartu kredit).
   - Catatan: Jika suatu saat butuh URL publik untuk integrasi eksternal, gunakan **Cloudflare Tunnel**.
2. **Alternatif Cloud Gratis (Bila Tersedia Kartu Verifikasi):**
   - **Oracle Cloud Always Free (ARM Ampere `VM.Standard.A1.Flex`)** — min. 4 GB RAM, 50–100 GB disk.
3. **Alternatif Cloud Tanpa Kartu (Tanpa WAHA):**
   - **Render Free** + **Turso/Supabase Free** + **Fonnte Free** *(kompromi: sleep ~50 detik saat sepi & watermark Fonnte)*.
4. **Backup:** Script `scripts/backup_database.py` dijadwalkan harian dan file backup disalin berkala keluar server.

---

## 6. Struktur Modul Backend (Target)

```text
app/
├── api/
│   ├── health.py
│   └── webhook.py              # /webhook/waha (+ opsional /webhook/fonnte)
├── core/
│   ├── config.py               # WHATSAPP_PROVIDER, WAHA_*, AI_ENABLED, CUTOFF_HOUR
│   └── logging.py
├── database/
│   ├── connection.py
│   ├── schema.sql              # + products, orders, promos
│   ├── repository.py
│   └── retention.py
├── routers/
│   └── intent_router.py        # Menu 1–8 + keyword daging/order/promo/lokasi/b2b
├── services/
│   ├── whatsapp_service.py     # Interface + WahaProvider + FonnteProvider
│   ├── product_service.py      # CRUD katalog harian & render teks katalog
│   ├── order_service.py        # State machine order 1/4–4/4 & ringkasan order
│   ├── promo_service.py        # Get/set/clear promo aktif
│   ├── admin_service.py        # DAFTAR, HARGA, STOK, UPDATE, PROMO, ORDER, BALAS, CEK, SELESAI
│   ├── ai_service.py           # Compact prompt, 4-6 history, max_tokens=350
│   ├── conversation_service.py # Orkestrasi rule-based, order flow, AI fallback
│   ├── knowledge_service.py    # Baca company.json, bot_config.json, faq.json
│   ├── customer_service.py
│   ├── session_service.py
│   ├── message_service.py
│   └── webhook_processor.py
└── main.py
```
