# WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

Chatbot WhatsApp untuk **PD. Daging Sapi HE Bungsu** (toko daging sapi segar di pasar tradisional) dengan arsitektur **Rule-Based duluan + AI Fallback ringan**, dirancang agar **hemat biaya operasional (target Rp0/bulan)** dan mudah dikelola pemilik toko langsung dari WhatsApp pribadi.

> **Catatan:** Seluruh nama potongan daging, harga, alamat, jam buka, dan promo bawaan adalah **data contoh** (`DATA CONTOH`) hingga diganti dengan data asli toko.

---

## Tech Stack

- **Backend:** Python 3.11 + FastAPI (Modular Monolith)
- **WhatsApp Gateway:** [WAHA](https://waha.devlike.pro/) (`devlikeapro/waha`, engine `NOWEB`) — cadangan: Fonnte
- **Database Dinamis:** SQLite (`customers`, `sessions`, `messages`, `admin_tickets`, `processed_messages`, `products`, `orders`, `promos`)
- **Knowledge Base Statis:** JSON (`knowledge/company.json`, `bot_config.json`, `faq.json`)
- **AI Fallback (Opsional/Ringan):** Groq Free Tier (`qwen/qwen3.8-27b`)
- **Containerization:** Docker Compose

---

## Fitur Utama

- **Menu Utama `1–8` & Variasi Respons Alami (0 Token AI):** sapaan kontekstual (pagi/siang/sore/malam WIB + nama WA) dan bank variasi kalimat anti-repeat agar tidak terasa kaku seperti bot.
- **Katalog & Stok Harian:** menampilkan harga/kg, minimal beli, status (`Tersedia` / `Menipis` / `Habis`), dan waktu **update terakhir**.
- **Pencatatan Order Eceran / PO Besok (4 Langkah):** produk & berat (mendukung desimal koma `0,5 kg` + estimasi awal otomatis) → request potong/giling → ambil di **Lapak Pasar / Gudang / Diantar** → **Hari Ini / PO Besok** (otomatis menyarankan PO lewat jam cut-off `10:00 WIB`) → ringkasan & konfirmasi `YA` → kode pendek **`O-1`, `O-2`, ...** *(bot tetap aktif agar pelanggan bebas cek harga atau tambah pesanan; bukti transfer tetap diteruskan otomatis ke admin melalui order aktif terakhir)*.
- **Pesanan Jumlah Besar / Usaha (B2B):** warung, rumah makan, katering, hajatan → kode tiket pendek **`T-1`, `T-2`, ...**
- **Promo Hari Ini:** cek promo aktif; jika kosong, diarahkan sopan ke katalog/grosir.
- **Rekomendasi Masakan (0 Token AI) & AI Fallback Ringan:** pertanyaan umum rendang/soto/rawon/sop/semur/steak/bakso/bakar-bakaran dijawab instan dari FAQ (`FAQ009`); pertanyaan bebas lain masuk ke Groq AI dengan konteks JSON *compact* (`max_tokens=350`, maks. 2 FAQ, 6 riwayat).
- **Forward Bukti Transfer Otomatis:** foto bukti transfer dari pelanggan yang sedang memiliki order/tiket aktif otomatis diteruskan ke WA pribadi Admin (`POST /api/sendImage`), dengan *fallback* otomatis ke notif teks jika non-gambar/gagal.
- **14 Perintah Admin via WA Pribadi:** `DAFTAR`, `HARGA`, `STOK`, `UPDATE` (multi-baris), `PROMO`, `PROMO HAPUS`, `ORDER`, `KONFIRMASI`, `LUNAS`/`SUDAH BAYAR`, `COD`, `BALAS`, `CEK`, `SELESAI`, `BANTUAN` (mendukung kode pendek `O-1`/`T-1` maupun kode lama `ORD-`/`TKT-`).
- **Auto-Pause & Auto-Close Tiket:** bot otomatis diam **khusus** saat ada tiket aktif **`T-x`** (order usaha/B2B menu `3` atau permintaan admin manual menu `8`), dan tiket idle otomatis ditutup setelah **12 jam** (`TICKET_AUTO_CLOSE_HOURS=12`) agar pelanggan tidak macet jika admin lupa mengetik `SELESAI`. Order eceran (`O-x`) tidak mem-pause bot.
- **Proteksi Anti-Blokir (Rate-Limit & Pacing Alami):** simulasi *sedang mengetik...* dengan jeda acak `1,0–2,2 detik`, jarak minimal antar pesan keluar (`0,8 detik`), batas `8 balasan/menit` per nomor pelanggan, serta variasi penutup `SELESAI`.
- **Web Admin UI (`/admin`, Desktop & Mobile):** dashboard ringan langsung di FastAPI (nol biaya tambahan, tanpa inbox chat web) dengan login password (`ADMIN_DASHBOARD_PASSWORD`), edit harga/stok massal, tambah/sembunyikan produk, kelola order `O-x`/tiket `T-x`, dan atur promo dengan pratinjau WhatsApp.

---

## Alur Sistem & Percakapan

*(Diadaptasi dari [docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html](docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html))*

### 1. Flowchart Sistem Utama (Pelanggan & Admin)

```mermaid
flowchart TD
    A["Pelanggan / Admin Chat ke WA Toko"] --> B{"Nomor terdaftar sebagai Admin?"}
    B -- "Ya" --> C["Perintah Admin\n(Update Harga, Stok, Promo,\nBalas & Tutup Order)"]
    B -- "Tidak" --> D{"Sedang ada tiket/order aktif?"}
    D -- "Ya" --> E["Bot Berhenti Otomatis (Pause)\nPesan / Bukti Transfer diteruskan ke WA Admin"]
    D -- "Tidak" --> F["Masuk ke Chatbot Otomatis\n(Menu 1-8, Katalog, Promo, Order, AI)"]
```

### 2. Alur Percakapan Lengkap (Conversation Flow)

```mermaid
flowchart TD
    S["Pelanggan Kirim Pesan ('Halo' / Pertanyaan)"] --> M["Bot Kirim Sambutan + Menu Utama (1-8)"]
    M --> K["1. Katalog & Harga\n(Status stok + Update terakhir)"]
    M --> O["2. Pesan Eceran / PO Besok"]
    M --> B2B["3. Usaha / Grosir\n(Tanya jenis, bagian & estimasi kg)"]
    M --> L["4-5. Lokasi, Jam Buka & Info Bayar\n(Lapak, Gudang, Antar, Transfer/COD)"]
    M --> P["6-8. Promo / Tanya AI / Admin"]

    K -. "ketik 2 / PESAN" .-> S1
    O --> S1["Langkah 1/4: Produk & Berat\n(mis. Paha 1 kg, Giling 0,5 kg)"]
    S1 --> S2["Langkah 2/4: Potong / Giling\n(utuh, rendang, soto, tipis, giling)"]
    S2 --> S3["Langkah 3/4: Serah Terima\n(Lapak / Gudang / Diantar + Alamat)"]
    S3 --> S4["Langkah 4/4: Jadwal & Cek Ringkasan\n(Hari Ini / PO Besok -> ketik YA)"]
    S4 --> H["Serah Terima ke Admin\nSimpan O-x / T-x + Kirim Ringkasan\nBot otomatis pause"]
    B2B -.-> H
    P -. "menu 8" .-> H

    H --> AD["Admin Balas dari WA Pribadi\nBALAS O-x <pesan>"]
    AD --> CL["Pelanggan Terima Balasan & Kirim Bukti Transfer\n(Foto otomatis diteruskan ke WA Admin)"]
    CL --> DONE["Admin Ketik SELESAI O-x\n(atau auto-close setelah 12 jam idle)\nBot aktif kembali"]
```

### 3. Alur Update Harian Admin (Cukup 1x Sehari)

```mermaid
flowchart LR
    U1["1. Pagi / Harga Berubah\n(Cek harga jagal & stok)"] --> U2["2. Kirim Perintah WA\n(UPDATE / HARGA / STOK / PROMO)"]
    U2 --> U3["3. Tersimpan di SQLite\n(+ tanggal & jam update)"]
    U3 --> U4["4. Tampil di Katalog\n(Pelanggan lihat info terbaru)"]
```

---

## Ringkasan Kata Kunci & Perintah Cepat

### Untuk Pelanggan
| Perintah / Kata Kunci | Fungsi |
|---|---|
| `MENU` | Tampilkan menu utama (`1–8`) |
| `1` / `HARGA` / `KATALOG` | Lihat katalog, harga/kg & status stok |
| `2` / `PESAN` | Mulai catat pesanan eceran / PO besok |
| `3` / `GROSIR` / `USAHA` | Pesan jumlah besar / langganan usaha |
| `4` / `LOKASI` | Alamat & jam buka Lapak Pasar dan Gudang |
| `5` / `BAYAR` | Cara pesan, antar & pembayaran |
| `6` / `PROMO` | Cek promo yang sedang aktif |
| `7` | Tanya seputar daging & masakan |
| `8` / `ADMIN` | Hubungi admin secara langsung |
| `BATAL` | Batalkan proses pengisian pesanan |

### Untuk Admin (Dari WA Pribadi Terdaftar)
| Perintah | Fungsi |
|---|---|
| `DAFTAR` | Lihat semua produk, harga & status stok |
| `HARGA <KODE> <ANGKA>` | Ubah harga per kg 1 produk |
| `STOK <KODE> <STATUS>` | Ubah status (`TERSEDIA` / `MENIPIS` / `HABIS`) |
| `UPDATE` *(multi-baris)* | Update banyak produk sekaligus dalam 1 pesan |
| `PROMO <isi>` | Pasang/ubah promo aktif |
| `PROMO HAPUS` | Matikan promo aktif |
| `ORDER` | Lihat daftar order yang masih aktif |
| `KONFIRMASI <KODE> <HARGA> [ONGKIR]` | Set harga pasti (+ ongkir) & kirim tagihan/rekening ke WA pelanggan |
| `LUNAS <KODE>` / `SUDAH BAYAR <KODE>` | Tandai pembayaran diterima & selesaikan order |
| `COD <KODE>` | Tandai order COD & selesaikan order |
| `BALAS <KODE> <pesan>` | Balas chat pelanggan lewat nomor toko |
| `CEK <KODE>` | Cek detail & status order/tiket |
| `SELESAI <KODE>` | Tutup order/tiket & aktifkan bot kembali |
| `BANTUAN` | Tampilkan panduan perintah admin |

---

## Contoh Katalog Daging *(Data Contoh)*

| Kode | Nama Produk | Harga / kg | Min. Beli | Status | Cocok Untuk |
|---|---|---:|---:|---|---|
| `HAS_DALAM` | Has Dalam (Tenderloin) | Rp150.000 | 0,5 kg | Tersedia | Steak, tumis, empal |
| `HAS_LUAR` | Has Luar (Sirloin) | Rp140.000 | 0,5 kg | Tersedia | Steak, tumis, yakiniku |
| `PAHA` | Daging Paha / Rendang | Rp130.000 | 0,5 kg | Tersedia | Rendang, semur, dendeng |
| `SENGKEL` | Sengkel (Shank) | Rp130.000 | 0,5 kg | Menipis | Soto, rawon, bakso |
| `SANDUNG` | Sandung Lamur (Brisket) | Rp115.000 | 0,5 kg | Tersedia | Soto betawi, rawon, sop |
| `TETELAN` | Tetelan Sapi | Rp75.000 | 0,5 kg | Habis | Kuah sop, bakso, soto |
| `TULANG` | Tulang Sop / Iga | Rp95.000 | 1 kg | Tersedia | Sop iga, konro, kaldu |
| `GILING` | Daging Giling | Rp135.000 | 0,5 kg | Tersedia | Bakso, burger, perkedel |
| `HATI` | Hati Sapi | Rp85.000 | 0,5 kg | Tersedia | Sambal goreng, rendang |

---

## Struktur Proyek

```text
.
├── app/
│   ├── api/            # Endpoint /health, /webhook/waha, /webhook/fonnte
│   ├── core/           # Konfigurasi Pydantic & logging
│   ├── database/       # schema.sql, connection, repository, retention
│   ├── routers/        # IntentRouter (Menu 1-8 & kata kunci daging sapi)
│   ├── services/       # whatsapp, product, promo, order, response_builder,
│   │                   # conversation, admin, ai, knowledge, webhook_processor
│   ├── .env.example
│   └── main.py
├── docs/               # Seluruh dokumen spesifikasi, proposal, panduan & HTML dummy
├── knowledge/          # company.json, bot_config.json, faq.json (statis)
├── scripts/            # init_database, seed_products, simulate_chat, backup/restore
├── tests/              # Suite unit & integration test (pytest)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

---

## Cara Menjalankan

### 1. Persiapan Lokal
```powershell
pip install -r requirements.txt
Copy-Item app\.env.example app\.env
python -m scripts.init_database
python -m scripts.seed_products
```

### 2. Coba Chat Tanpa Nomor WA (Simulator Terminal)
```powershell
python -m scripts.simulate_chat --demo   # demo otomatis end-to-end
python -m scripts.simulate_chat          # mode interaktif (/admin, /user, /reset)
```

### 3. Jalankan Test Suite
```powershell
pytest -v
```

### 4. Jalankan dengan Docker Compose + WAHA (Saat Nomor WA Toko Siap)
1. Lengkapi `ADMIN_NUMBERS`, `WAHA_API_KEY`, `WAHA_WEBHOOK_HMAC_KEY`, dan `GROQ_API_KEY` *(opsional)* di `app/.env`.
2. Jalankan:
   ```powershell
   docker compose up -d --build
   ```
3. Buka `http://localhost:3000/` untuk scan QR nomor WA toko *(port 3000 & 8000 hanya terikat ke `127.0.0.1`)*. Panduan lengkap: [docs/Panduan-Scan-QR-WAHA-Lokal.md](docs/Panduan-Scan-QR-WAHA-Lokal.md).

---

## Dokumentasi Lengkap

- [docs/SRS_Chatbot.md](docs/SRS_Chatbot.md) — Kebutuhan fungsional, non-fungsional & batasan
- [docs/System-Architecture.md](docs/System-Architecture.md) — Arsitektur Docker, WAHA (`NOWEB`) & strategi AI hemat
- [docs/Database-Design.md](docs/Database-Design.md) — Skema SQLite, ERD & pemisahan JSON vs DB
- [docs/Conversation-Flow.md](docs/Conversation-Flow.md) — Alur percakapan, perintah admin & variasi alami
- [docs/Implementation-Plan.md](docs/Implementation-Plan.md) — Rencana pengembangan bertahap
- [docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html](docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html) — Dokumen visual siap cetak PDF (flowchart SVG + mockup chat WA)
- [docs/Proposal-Chatbot-PD-Daging-Sapi-HE-Bungsu.md](docs/Proposal-Chatbot-PD-Daging-Sapi-HE-Bungsu.md) — Proposal & daftar pertanyaan discovery
- [docs/Panduan-Scan-QR-WAHA-Lokal.md](docs/Panduan-Scan-QR-WAHA-Lokal.md) — Panduan run Docker & scan QR
- [docs/Panduan-Daftar-Oracle-Cloud-Always-Free.md](docs/Panduan-Daftar-Oracle-Cloud-Always-Free.md) — Panduan opsional server gratis Oracle Cloud

---

## Catatan Keamanan & Batasan

- **Jangan commit file rahasia:** pastikan `app/.env`, `.sessions/`, `data/*.db`, dan `logs/` tetap diabaikan oleh `.gitignore`.
- Bot **tidak memproses pembayaran otomatis**; transfer/COD tetap dikonfirmasi admin.
- Harga di bot adalah **estimasi awal**; total akhir mengikuti berat timbangan asli.
- Status stok diperbarui **1x sehari** (`Tersedia` / `Menipis` / `Habis`), bukan potong stok per gram *real-time*.
- Tidak digunakan untuk **broadcast massal** ke nomor asing agar nomor WA toko tetap aman dari risiko blokir.
