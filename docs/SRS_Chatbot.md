# SOFTWARE REQUIREMENTS SPECIFICATION (SRS)
## WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

**Versi:** 2.0 – Draft  
**Status:** Draft (Menunggu Konfirmasi Data Asli Toko)  
**Tanggal:** 28 Desember 2026  
**Basis Template:** Migrasi dari template Travel Agent ke PD. Daging Sapi HE Bungsu

---

# 1. PENDAHULUAN

## 1.1 Tujuan Dokumen

Dokumen SRS ini mendefinisikan kebutuhan fungsional, non-fungsional, batasan, dan strategi efisiensi AI untuk **WhatsApp Chatbot PD. Daging Sapi HE Bungsu**. Dokumen ini menjadi acuan bersama bersama:
- [System-Architecture.md](System-Architecture.md)
- [Database-Design.md](Database-Design.md)
- [Conversation-Flow.md](Conversation-Flow.md)
- [Implementation-Plan.md](Implementation-Plan.md)

> **Catatan:** Seluruh nama potongan daging, harga, alamat, jam buka, dan promo pada dokumen ini adalah **data contoh** dan akan diganti setelah data asli pemilik toko diterima.

## 1.2 Latar Belakang & Tujuan Bisnis

PD. Daging Sapi HE Bungsu adalah toko daging sapi di pasar tradisional yang ingin memperluas layanan melalui WhatsApp dengan biaya operasional minimal (**target Rp0/bulan**). Fokus utama pelanggan saat ini adalah **rumah tangga/eceran**, dengan kesiapan berkembang ke **langganan usaha (warung, rumah makan, katering, hajatan)**.

Tujuan sistem:
1. Memudahkan pelanggan melihat **katalog daging, harga harian, status stok, dan promo aktif**.
2. Membantu pelanggan mencatat **pesanan (Order Draft)** untuk ambil di **lapak pasar**, ambil di **gudang**, **diantar**, atau **Pre-Order besok**.
3. Memudahkan admin melakukan **update harga, status stok, dan promo cukup 1x sehari lewat WhatsApp**.
4. Menjaga **penggunaan AI tetap ringan dan gratis** (Rule-Based sebagai jalur utama, AI hanya cadangan).

## 1.3 Definisi & Istilah

| Istilah | Definisi |
|---|---|
| WAHA | *WhatsApp HTTP API* (open source, self-hosted) sebagai gateway WhatsApp menggunakan engine `NOWEB`. |
| Rule-Based | Pemrosesan pesan menggunakan aturan, menu angka, dan kata kunci (0 token AI). |
| Order Draft | Pesanan yang dicatat bot untuk kemudian dikonfirmasi stok asli, timbangan, ongkir, dan pembayarannya oleh admin. |
| Admin Relay | Mekanisme serah terima percakapan ke admin WA pribadi dengan *pause* bot otomatis. |
| Status Stok | Status sederhana harian: `TERSEDIA` / `MENIPIS` / `HABIS` (bukan stok gram real-time). |
| PO Besok | Pre-Order untuk pengambilan atau pengiriman hari berikutnya. |

---

# 2. KEBUTUHAN FUNGSIONAL

## 2.1 Fitur Pelanggan

| Kode | Fitur | Deskripsi | Jalur Proses |
|---|---|---|---|
| FR-01 | Sambutan & Menu Utama | Menampilkan sambutan & Menu 1–8 saat pelanggan menyapa atau mengetik `MENU`. | Rule-Based |
| FR-02 | Katalog & Harga Harian | Menampilkan daftar potongan daging dari SQLite, harga/kg, min. beli, status stok, dan waktu **update terakhir**. | Rule-Based |
| FR-03 | Detail Produk & Masakan | Menampilkan saran masakan dan catatan potongan saat pelanggan menyebut nama produk. | Rule-Based |
| FR-04 | Pemesanan Eceran / PO Besok | Form bertahap 4 langkah: produk & berat → request potong/giling → serah terima (lapak/gudang/antar) → jadwal (hari ini/besok) → ringkasan & konfirmasi `YA` → kode `ORD-xxx` ke Admin. | Rule-Based (State Sesi) |
| FR-05 | Pesanan Usaha / Grosir (B2B) | Menanyakan jenis usaha, kebutuhan daging & perkiraan kg, lalu meneruskan tiket ke Admin (`TKT-xxx`). | Rule-Based + Handover |
| FR-06 | Lokasi & Jam Buka | Menampilkan alamat & jam operasional **Lapak Pasar** dan **Gudang**. | Rule-Based |
| FR-07 | Cara Pesan, Antar & Bayar | Menjelaskan alur pesan, batas jam hari ini vs PO besok, metode antar, dan metode bayar. | Rule-Based |
| FR-08 | Promo Hari Ini | Menampilkan promo aktif dari SQLite; jika kosong, tampil pesan sopan mengarah ke katalog/grosir. | Rule-Based |
| FR-09 | Balasan Luar Jam Buka | Menginformasikan toko sedang tutup namun tetap mengizinkan cek katalog & catat PO besok. | Rule-Based |
| FR-10 | Tanya Bebas (AI Ringan) | Menjawab pertanyaan natural seputar daging & masakan berdasarkan data resmi toko tanpa mengarang harga/stok. | AI Fallback (Groq) |
| FR-11 | Hubungi Admin | Membuat/memakai ulang tiket aktif (`TKT-xxx`), mengirim notifikasi ke Admin, dan menghentikan balasan otomatis bot sementara. | Rule-Based + Handover |
| FR-12 | Pembatalan Alur Order | Perintah `BATAL` kapan saja untuk keluar dari pengisian pesanan. | Rule-Based |

## 2.2 Fitur Admin (Melalui Nomor WA Pribadi Whitelist)

| Kode | Perintah | Fungsi |
|---|---|---|
| AD-01 | `DAFTAR` | Menampilkan seluruh kode produk, harga/kg, status stok, dan waktu update terakhir. |
| AD-02 | `HARGA <KODE> <ANGKA>` | Mengubah harga per kg 1 produk. |
| AD-03 | `STOK <KODE> <STATUS>` | Mengubah status stok (`TERSEDIA` / `MENIPIS` / `HABIS`). |
| AD-04 | `UPDATE` *(multi-baris)* | Memperbarui banyak produk sekaligus dalam 1 pesan. |
| AD-05 | `PROMO <isi>` | Memasang atau memperbarui promo aktif. |
| AD-06 | `PROMO HAPUS` | Menonaktifkan promo yang sedang aktif. |
| AD-07 | `ORDER` | Melihat daftar order/tiket yang masih aktif/menunggu. |
| AD-08 | `BALAS <KODE> <pesan>` | Mengirim balasan ke pelanggan melalui nomor WhatsApp toko. |
| AD-09 | `CEK <KODE>` | Melihat ringkasan & status tiket/order tertentu. |
| AD-10 | `SELESAI <KODE>` | Menutup tiket/order & mengaktifkan kembali bot untuk pelanggan. |
| AD-11 | `BANTUAN` | Menampilkan panduan perintah admin. |

---

# 3. KEBUTUHAN NON-FUNGSIONAL

1. **Efisiensi AI & Biaya Gratis:**
   - Minimal 80–90% interaksi ditangani **Rule-Based** (0 token AI).
   - AI (Groq Free Tier) hanya dipanggil saat pesan tidak cocok dengan menu, perintah, kata kunci, maupun state pemesanan aktif.
   - Jika kuota AI habis (`RATE_LIMIT`) atau error, bot tetap merespons dengan fallback menu & arahan ke Admin.
2. **Keamanan:**
   - Perintah admin hanya diterima dari nomor yang terdaftar pada `ADMIN_NUMBERS`.
   - Webhook WAHA diverifikasi menggunakan `X-Webhook-Hmac` (HMAC-SHA512 hex).
   - API WAHA diamankan dengan `X-Api-Key` dan **tidak diekspos ke internet publik**.
   - Kunci API dan konfigurasi internal tidak pernah dikirim ke pelanggan maupun AI prompt.
3. **Keandalan:**
   - Deduplikasi event webhook menggunakan `processed_messages`.
   - Sesi WAHA disimpan di volume persisten (`.sessions`) agar tidak scan QR ulang saat restart.
   - Backup SQLite berkala menggunakan `scripts/backup_database.py`.
4. **Kinerja & Deployment Ringan:**
   - Dapat berjalan dalam 1 perangkat/server kecil (Docker Compose: `waha` engine `NOWEB` + `chatbot-api` FastAPI + SQLite).

---

# 4. BATASAN & HAL DI LUAR CAKUPAN TAHAP 1

1. Bot **tidak memproses pembayaran otomatis** (transfer/QRIS/COD tetap dikonfirmasi admin).
2. Harga total di bot adalah **estimasi awal**; nominal akhir mengikuti berat timbangan asli.
3. Status stok diperbarui **1x sehari** (bukan potong stok per gram secara *real-time* dari transaksi offline).
4. Tidak mendukung **broadcast massal** ke nomor asing (menghindari risiko blokir pada gateway *unofficial*).
5. Tidak ada dashboard web admin terpisah pada Tahap 1 (seluruh pengelolaan via WhatsApp admin).
6. Migrasi ke **Meta WhatsApp Cloud API (resmi)** disiapkan sebagai opsi jangka panjang lewat abstraksi provider pesan.
