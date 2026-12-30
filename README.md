# WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

Chatbot WhatsApp untuk **PD. Daging Sapi HE Bungsu** (toko daging sapi segar di pasar tradisional) dengan arsitektur **Rule-Based duluan + AI Fallback ringan**, dirancang agar **hemat biaya operasional (target Rp0/bulan)** dan mudah dikelola pemilik toko dari **WhatsApp pribadi** maupun **Web Admin UI (`/admin`)**.

> **Catatan:** Seluruh nama potongan daging, harga, alamat, jam buka, nomor rekening, dan promo bawaan adalah **data contoh** (`DATA CONTOH`) hingga diganti dengan data asli toko.

---

## Tech Stack

- **Backend:** Python 3.11 + FastAPI (Modular Monolith)
- **WhatsApp Gateway:** [WAHA](https://waha.devlike.pro/) (`devlikeapro/waha`, engine `NOWEB`) — cadangan: Fonnte
- **Database Dinamis:** SQLite (`customers`, `sessions`, `messages`, `admin_tickets`, `processed_messages`, `products`, `orders`, `promos`, `store_status` — **9 tabel**)
- **Knowledge Base Statis:** JSON (`knowledge/company.json`, `bot_config.json`, `faq.json`)
- **AI Fallback (Opsional/Ringan):** Groq Free Tier (`qwen/qwen3.8-27b`, ~750–900 token per panggilan bebas)
- **Web Admin UI:** HTML/CSS/JS ringan langsung di FastAPI (~94 KB, tanpa CDN / framework eksternal)
- **Containerization:** Docker Compose

---

## Fitur Utama (Versi 1)

- **Menu Utama `1–8` & Variasi Respons Alami (`0 token AI`):** sapaan kontekstual (pagi/siang/sore/malam WIB + nama WA) dan bank variasi kalimat anti-repeat agar tidak terasa kaku seperti bot.
- **Katalog & Stok Harian:** menampilkan harga/kg, minimal beli, status (`Tersedia` / `Menipis` / `Habis`), dan waktu **update terakhir**.
- **Multi-Promo Cerdas (Kuota & Syarat Serah Terima):**
  - Mendukung **1, 2, 3+ promo aktif** sekaligus dengan **batas kuota order** (`sisa X slot`, otomatis disembunyikan saat penuh tapi tetap tampil di `/admin` sebagai *Kuota Habis*).
  - Mendukung syarat serah terima per promo: **Semua**, **Khusus Ambil Toko** (*Lapak / Gudang*), atau **Khusus Diantar / Ojol** — lengkap dengan deteksi bentrok promo & opsi **`LEPAS PROMO`**.
  - Pelanggan bisa langsung membalas angka promo (`1`, `2`, ...) dari **Menu `6`**, menggabung beberapa promo (`order_promo_more`), menambah daging reguler (`order_promo_addons`), atau ketik **`KEMBALI`** jika tidak jadi ambil promo.
- **Pencatatan Order Eceran / PO Besok (4 Langkah):** produk & berat (mendukung desimal koma `0,5 kg` + estimasi awal otomatis) → **request potong, giling, atau catatan lainnya** → ambil di **Lapak Pasar / Gudang / Diantar** → **Hari Ini / PO Besok** (otomatis menyarankan PO lewat jam cut-off `10:00 WIB`) → ringkasan & konfirmasi `YA` → kode pendek **`O-1`, `O-2`, ...** *(bot tetap aktif agar pelanggan bebas cek harga atau tambah pesanan)*.
- **Konfirmasi Harga Pasti & Tagihan Transfer/COD (`Opsi B`):**
  - Admin menetapkan **Harga Daging** (+ **Ongkir** khusus pesanan *Diantar*) dengan tombol **`- / +`** tanpa mengetik di `/admin`, atau lewat `KONFIRMASI <KODE> <HARGA> [ONGKIR]` di WA.
  - Bot otomatis mengirim **rincian tagihan + rekening Transfer Bank / info Tunai/COD** dari `knowledge/company.json` *(tanpa QRIS)*.
  - Pernyataan seperti *"saya bayar cod yaa"* dibalas ramah dengan terima kasih & dikirim ke notif admin (`PAYMENT_COD_CHOICE`).
  - Saat admin menekan **`Sudah Bayar`** / **`COD`** (di UI atau `LUNAS` / `COD` di WA), order langsung berstatus **Selesai** dan masuk tab **Penjualan** memakai **harga pasti**.
- **Pesanan Jumlah Besar / Usaha (B2B):** warung, rumah makan, katering, hajatan → kode tiket pendek **`T-1`, `T-2`, ...**
- **Mode Toko Libur / Tutup Sementara:** aktifkan dari bar status `/admin` dengan keterangan, tanggal buka/open order lagi, serta opsi **tetap terima titip PO** atau **tutup order sementara** (divalidasi ulang hingga saat pelanggan ketik `YA`).
- **Rekomendasi Masakan (`0 token AI`) & AI Fallback Ringan:** pertanyaan umum rendang/soto/rawon/sop/semur/steak/bakso dijawab instan dari FAQ; pertanyaan bebas lain masuk ke Groq AI dengan konteks JSON *compact* (`max_tokens=350`, maks. 2 FAQ, 6 riwayat, serta seluruh promo aktif + sisa kuota + syarat).
- **Forward Bukti Transfer Otomatis:** foto bukti transfer dari pelanggan yang memiliki order (`O-x`) atau tiket (`T-x`) aktif otomatis diteruskan ke WA pribadi Admin (`POST /api/sendImage`), dengan *fallback* otomatis ke notif teks jika non-gambar/gagal.
- **14 Perintah Admin via WA Pribadi:** `DAFTAR`, `HARGA`, `STOK`, `UPDATE`, `PROMO`, `PROMO HAPUS`, `ORDER`, `KONFIRMASI`, `LUNAS`/`SUDAH BAYAR`, `COD`, `BALAS`, `CEK`, `SELESAI`, `BANTUAN` (mendukung kode pendek `O-1`/`T-1` maupun kode lama `ORD-`/`TKT-`).
- **Auto-Pause & Auto-Close Tiket:** bot otomatis diam **khusus** saat ada tiket aktif **`T-x`** (order usaha/B2B menu `3` atau permintaan admin manual menu `8`), dan tiket idle otomatis ditutup setelah **12 jam** (`TICKET_AUTO_CLOSE_HOURS=12`). Order eceran (`O-x`) tidak mem-pause bot.
- **Proteksi Anti-Blokir (Rate-Limit & Pacing Alami):** simulasi *sedang mengetik...* dengan jeda acak `1,0–2,2 detik`, jarak minimal antar pesan keluar (`0,8 detik`), batas `8 balasan/menit` per nomor pelanggan, serta variasi penutup.
- **Web Admin UI (`/admin`, Desktop & Mobile):**
  - Login password (`ADMIN_DASHBOARD_PASSWORD`), **tab aktif tersimpan saat refresh**, bar status **Toko Buka / Libur**.
  - **Katalog & Stok:** edit harga/stok massal, tambah/sembunyikan produk.
  - **Order & Tiket:** modal konfirmasi harga pasti stepper **`- / +`**, tombol **`Sudah Bayar` / `COD`**, popup pratinjau + **`Salin Pesan WA`** saat WAHA belum aktif, dan **notifikasi order baru real-time** (polling 5 detik + banner hijau + suara alarm 3-nada berulang yang tersimpan di `localStorage`).
  - **Promo:** kelola banyak promo, edit isi, batas kuota (`Tanpa batas` / `Batasi kuota`), reset terpakai, syarat `Semua` / `Ambil Toko` / `Diantar / Ojol`, & pratinjau WA live.
  - **Penjualan & Riwayat Order:** KPI Hari Ini / Bulan Ini / Total *(memprioritaskan `final_total` lalu fallback `estimated_total`)*, rekap *Lunas* vs *COD*, grafik batang 7 hari, pencarian/filter, dan **`Export CSV`** *(UTF-8 BOM aman untuk Excel)*.

---

## Alur Sistem & Percakapan

*(Diadaptasi dari [docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html](docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html))*

### 1. Flowchart Sistem Utama (Pelanggan & Admin)

```mermaid
flowchart TD
    A["Pelanggan / Admin Chat ke WA Toko"] --> B{"Nomor terdaftar sebagai Admin?"}
    B -- "Ya" --> C["14 Perintah Admin\n(Update Harga, Stok, Promo,\nKonfirmasi, Lunas/COD, Balas)"]
    B -- "Tidak" --> D{"Sedang ada tiket aktif (T-x)?"}
    D -- "Ya" --> E["Bot Pause Otomatis\nPesan / Bukti Transfer diteruskan ke WA Admin"]
    D -- "Tidak" --> F["Masuk ke Chatbot Otomatis\n(Menu 1-8, Katalog, Multi-Promo, Order, AI)"]
```

### 2. Alur Percakapan Lengkap & Konfirmasi Pembayaran

```mermaid
flowchart TD
    S["Pelanggan Kirim Pesan ('Halo' / Pertanyaan)"] --> M["Bot Kirim Sambutan + Menu Utama (1-8)\n(+ Banner Libur jika sedang tutup)"]
    M --> K["1. Katalog & Harga\n(Status stok + Update terakhir)"]
    M --> O["2. Pesan Eceran / PO Besok"]
    M --> B2B["3. Usaha / Grosir -> Tiket T-x (Bot Pause)"]
    M --> L["4-5. Lokasi, Jam Buka & Info Bayar\n(Lapak, Gudang, Antar, Transfer/COD)"]
    M --> P["6. Multi-Promo\n(Balas 1-N -> tambah promo/daging/KEMBALI)"]
    M --> Q["7-8. Tanya AI / Hubungi Admin"]

    K -. "ketik 2 / PESAN" .-> S1
    P -. "pilih promo" .-> S1
    O --> S1["Langkah 1/4: Produk & Berat / Promo\n(bisa gabung promo + daging reguler)"]
    S1 --> S2["Langkah 2/4: Potong / Giling / Catatan Lainnya"]
    S2 --> S3["Langkah 3/4: Serah Terima\n(Cek syarat Ambil Toko / Ojol + LEPAS PROMO)"]
    S3 --> S4["Langkah 4/4: Jadwal & Cek Ringkasan -> ketik YA"]
    S4 --> H["Order Tercatat (O-x)\nNotif ke WA Admin & /admin\n(Bot TETAP aktif untuk eceran)"]

    H --> CF["Admin Set Harga Pasti (- / +) + Ongkir\nvia /admin atau KONFIRMASI O-x <harga> [ongkir]"]
    CF --> BILL["Bot Kirim Rincian Tagihan & Rekening Transfer/COD"]
    BILL --> PAY["Pelanggan Kirim Bukti Transfer (/foto)\natau Bilang Bayar COD"]
    PAY --> DONE["Admin Klik Sudah Bayar / COD\n(atau LUNAS / COD O-x)\n-> Status Selesai & Masuk Penjualan"]
```

### 3. Alur Update Harian Admin

```mermaid
flowchart LR
    U1["1. Pagi / Harga Berubah\n(Cek harga jagal & stok)"] --> U2["2. Update via WA atau /admin\n(Harga, Stok, Promo, Libur/Buka)"]
    U2 --> U3["3. Tersimpan di SQLite\n(+ tanggal & jam update)"]
    U3 --> U4["4. Tampil Live di Bot\n(Pelanggan lihat info terbaru)"]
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
| `5` / `BAYAR` | Cara pesan, antar & pembayaran *(Transfer Bank / COD)* |
| `6` / `PROMO` | Lihat & langsung pilih promo aktif (`1`, `2`, ...) |
| `7` | Tanya seputar daging & masakan |
| `8` / `ADMIN` | Hubungi admin secara langsung |
| `Ambil promo` / `Ambil promo 1` | Ambil promo dari langkah `[1/4]` |
| `CUKUP` / `TIDAK` | Lanjut tanpa tambah promo/daging lain |
| `KEMBALI` / `LEPAS PROMO` | Batal ambil promo (item reguler tetap tersimpan) |
| `saya bayar cod yaa` | Dicatat sebagai pilihan COD + notif ke admin |
| `BATAL` | Batalkan proses pengisian pesanan |

### Untuk Admin (Dari WA Pribadi Terdaftar)
| Perintah | Fungsi |
|---|---|
| `DAFTAR` | Lihat semua produk, harga & status stok |
| `HARGA <KODE> <ANGKA>` | Ubah harga per kg 1 produk |
| `STOK <KODE> <STATUS>` | Ubah status (`TERSEDIA` / `MENIPIS` / `HABIS`) |
| `UPDATE` *(multi-baris)* | Update banyak produk sekaligus dalam 1 pesan |
| `PROMO <isi>` | Pasang/ubah promo aktif |
| `PROMO HAPUS` | Matikan semua promo aktif |
| `ORDER` | Lihat daftar order yang masih aktif |
| `KONFIRMASI <KODE> <HARGA> [ONGKIR]` | Set harga pasti (+ ongkir) & kirim tagihan/rekening ke WA pelanggan |
| `LUNAS <KODE>` / `SUDAH BAYAR <KODE>` | Tandai pembayaran diterima & selesaikan order |
| `COD <KODE>` | Tandai order COD & selesaikan order |
| `BALAS <KODE> <pesan>` | Balas chat pelanggan lewat nomor toko *(tanpa mengubah status order)* |
| `CEK <KODE>` | Cek detail, total pasti & status pembayaran order/tiket |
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
│   ├── api/            # Endpoint /health, /webhook/waha, /webhook/fonnte, /admin (admin_ui.py)
│   ├── core/           # Konfigurasi Pydantic & logging
│   ├── database/       # schema.sql (9 tabel), connection + migrasi idempoten, repository, retention
│   ├── routers/        # IntentRouter (Menu 1-8, PAYMENT_COD_CHOICE & kata kunci daging sapi)
│   ├── services/       # whatsapp, product, promo, store_status, order, response_builder,
│   │                   # conversation, admin, ai, knowledge, rate_limiter, webhook_processor
│   ├── templates/      # admin_dashboard.html (UI desktop & mobile, zero CDN)
│   ├── .env.example
│   └── main.py
├── docs/               # Spesifikasi, proposal, panduan, spec & plan di docs/superpowers/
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
Isi minimal `ADMIN_DASHBOARD_PASSWORD` (dan opsional `ADMIN_SESSION_SECRET`, `GROQ_API_KEY`) di `app/.env` untuk mengaktifkan login `/admin` dan AI fallback.

### 2. Jalankan Backend & Web Admin UI (`/admin`)
```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Buka `http://localhost:8000/admin` (atau dari HP di WiFi yang sama: `http://<IP-Laptop>:8000/admin`).

### 3. Coba Chat Tanpa Nomor WA (Simulator Terminal Real-Time)
```powershell
python -m scripts.simulate_chat --demo   # demo otomatis end-to-end
python -m scripts.simulate_chat          # mode interaktif sinkron dengan /admin
```
Perintah simulator: `/admin` (14 perintah admin aktif penuh), `/user`, `/bukti` (simulasi kirim foto bukti transfer), `/ceknotif`, `/reset`, `/keluar`. Notifikasi tagihan & `Sudah Bayar`/`COD` dari `/admin` tampil otomatis secara real-time.

### 4. Jalankan Test Suite
```powershell
pytest -v
```

### 5. Jalankan dengan Docker Compose + WAHA (Saat Nomor WA Toko Siap)
1. Lengkapi `ADMIN_NUMBERS`, `WAHA_API_KEY`, `WAHA_WEBHOOK_HMAC_KEY`, `ADMIN_DASHBOARD_PASSWORD`, dan `GROQ_API_KEY` *(opsional)* di `app/.env`.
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
- [docs/superpowers/specs/2026-12-29-konfirmasi-pembayaran-design.md](docs/superpowers/specs/2026-12-29-konfirmasi-pembayaran-design.md) — Desain konfirmasi harga pasti, tagihan transfer/COD & notifikasi
- [docs/superpowers/plans/2026-12-29-konfirmasi-pembayaran.md](docs/superpowers/plans/2026-12-29-konfirmasi-pembayaran.md) — Rencana implementasi konfirmasi pembayaran
- [docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html](docs/Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html) — Dokumen visual siap cetak PDF (flowchart SVG + mockup chat WA)
- [docs/Proposal-Chatbot-PD-Daging-Sapi-HE-Bungsu.md](docs/Proposal-Chatbot-PD-Daging-Sapi-HE-Bungsu.md) — Proposal & daftar pertanyaan discovery
- [docs/Panduan-Scan-QR-WAHA-Lokal.md](docs/Panduan-Scan-QR-WAHA-Lokal.md) — Panduan run Docker & scan QR
- [docs/Panduan-Daftar-Oracle-Cloud-Always-Free.md](docs/Panduan-Daftar-Oracle-Cloud-Always-Free.md) — Panduan opsional server gratis Oracle Cloud

---

## Catatan Keamanan & Batasan

- **Jangan commit file rahasia:** pastikan `app/.env`, `.sessions/`, `data/*.db`, dan `logs/` tetap diabaikan oleh `.gitignore`.
- Bot **tidak memproses pembayaran otomatis**; transfer bank & tunai/COD tetap dikonfirmasi admin.
- Harga awal di bot adalah **estimasi awal**; total akhir mengikuti berat timbangan asli & ongkir yang dikonfirmasi admin.
- Status stok diperbarui **1x sehari** (`Tersedia` / `Menipis` / `Habis`), bukan potong stok per gram *real-time*.
- Tidak digunakan untuk **broadcast massal** ke nomor asing agar nomor WA toko tetap aman dari risiko blokir.
