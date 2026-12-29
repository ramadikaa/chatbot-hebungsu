# Proposal & Dokumen Discovery
## Chatbot WhatsApp — PD. Daging Sapi HE Bungsu

> **Status Dokumen:** Draft Awal untuk Diskusi dengan Pemilik Usaha  
> **Catatan:** Seluruh nama produk, harga, alamat, jam operasional, dan nomor telepon pada dokumen ini adalah **data contoh** untuk gambaran sistem dan akan diganti dengan data asli dari PD. Daging Sapi HE Bungsu.

---

## 1. Ringkasan Singkat

**PD. Daging Sapi HE Bungsu** berencana memperluas layanan penjualan daging sapi dari pasar tradisional ke **WhatsApp** menggunakan **chatbot** dengan tujuan:

1. Memudahkan pelanggan **melihat katalog potongan daging, harga, dan status stok harian** kapan saja.
2. Membantu pelanggan **mencatat pesanan (order)** secara rapi tanpa harus bolak-balik tanya format pemesanan.
3. Melayani **pembeli rumah tangga (eceran)** sebagai fokus utama, sekaligus **siap berkembang ke pelanggan usaha (warung, rumah makan, katering, hajatan)**.
4. Menjaga **biaya operasional seminimal mungkin** dan **memudahkan pengelolaan harian** (update harga & stok cukup **sehari sekali** lewat WhatsApp admin, tanpa perlu aplikasi kasir atau langganan software mahal).

---

## 2. Ruang Lingkup Tahap 1

### Termasuk dalam Tahap 1
* Menu utama interaktif di WhatsApp (ramah pengguna pasar, bahasa santai & sopan).
* **Katalog daging harian** lengkap dengan harga per kg, saran masakan, status stok (`Tersedia` / `Menipis` / `Habis`), dan keterangan waktu **update terakhir**.
* **Pencatatan pesanan (Order Draft)** untuk pembelian eceran maupun permintaan usaha/jumlah besar.
* Pilihan serah terima fleksibel:
  * **Ambil di lapak pasar**
  * **Ambil langsung ke gudang** (menyesuaikan jam operasional)
  * **Diantar / kurir**
  * **Pesan untuk besok (Pre-Order)** maupun hari ini (sesuai jam buka)
* **Notifikasi & serah terima ke Admin WhatsApp** (tiket otomatis, bot berhenti membalas otomatis saat admin sedang menangani pelanggan).
* **Perintah Admin harian lewat WhatsApp** untuk update harga & status stok 1x sehari tanpa menyentuh kode/server.
* **Tanya jawab bebas dibantu AI** untuk pertanyaan umum (misal saran potongan daging untuk rendang/sop/semur) dengan batasan ketat agar AI **tidak mengarang harga, stok, atau janji pesanan**.

### Belum Termasuk di Tahap 1 *(agar tetap ringan & aman)*
* Pembayaran otomatis / payment gateway di dalam chat (pembayaran tetap dikonfirmasi admin).
* Pemotongan stok otomatis per gram secara *real-time* dari penjualan offline di lapak.
* Perhitungan ongkir otomatis via API kurir pihak ketiga.
* Broadcast promosi massal otomatis (untuk menjaga keamanan nomor WhatsApp dari risiko blokir).
* Dashboard web admin terpisah (seluruh kontrol harian dilakukan lewat WhatsApp admin).

---

## 3. Alur Sistem

### A. Alur Pelanggan & Admin

```mermaid
flowchart TD
    A["Pelanggan Chat WA Toko"] --> B{"Nomor Terdaftar\nsebagai Admin?"}
    B -- "Ya" --> C["Proses Perintah Admin\n(Update Harga / Stok /\nBalas & Tutup Order)"]
    B -- "Tidak" --> D{"Ada Tiket / Order\nAktif dengan Admin?"}
    D -- "Ya" --> E["Bot Pause Otomatis\nTeruskan Pesan ke Admin"]
    D -- "Tidak" --> F["Menu & Intent Router\n(Rule-Based)"]
    F --> G["Katalog & Harga\n(Dari SQLite + Update Terakhir)"]
    F --> H["Catat Pesanan (Order Draft)\nProduk, Berat, Potong/Giling,\nLapak / Gudang / Antar,\nHari Ini / Besok"]
    F --> I["Info Lokasi, Jam Buka,\n& Cara Pesan"]
    F --> J["Pertanyaan Bebas\n(AI Groq + Data Toko)"]
    H --> K["Simpan Order ke SQLite\n+ Kirim Ringkasan ke WA Admin"]
    K --> L["Admin Cek Stok Aktual,\nTimbang, Ongkir & Konfirmasi Bayar"]
    L --> M["Admin Ketik SELESAI\nBot Aktif Kembali"]
```

### B. Alur Operasional Harian (1x Sehari)

```mermaid
flowchart LR
    P["Pagi / Saat Harga Jagal Berubah"] --> Q["Admin Kirim Perintah Singkat\nke Nomor WA Toko"]
    Q --> R["Update Harga & Status Stok\ndi Database SQLite"]
    R --> S["Timestamp 'Update Terakhir'\nOtomatis Diperbarui"]
    S --> T["Pelanggan Lihat Info\nTerbaru di Katalog"]
```

---

## 4. Rancangan Menu & Contoh Data Katalog *(Data Contoh)*

### Contoh Menu Utama WhatsApp
```text
Halo! Selamat datang di PD. Daging Sapi HE Bungsu.
Siap bantu info harga daging hari ini & pencatatan pesanan.

Silakan pilih menu:
1. Lihat Katalog & Harga Hari Ini
2. Pesan Daging (Eceran / Pre-Order Besok)
3. Pesan Jumlah Besar / Langganan Usaha
4. Lokasi & Jam Buka (Lapak Pasar & Gudang)
5. Cara Pesan, Antar & Pembayaran
6. Tanya Seputar Daging & Masakan
7. Hubungi Admin

Ketik angka pilihan Anda atau langsung tulis pertanyaan.
```

### Contoh Struktur Katalog Produk *(Data Contoh — Wajib Diganti Data Asli)*

| Kode | Nama Produk | Harga Eceran/kg *(Contoh)* | Min. Beli | Status *(Contoh)* | Cocok Untuk | Catatan Usaha/Grosir *(Opsional)* |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `HAS_DALAM` | Has Dalam (Tenderloin) | Rp150.000 | 0,5 kg | Tersedia | Steak, tumis, empal | Hubungi admin utk ≥10 kg |
| `HAS_LUAR` | Has Luar (Sirloin) | Rp140.000 | 0,5 kg | Tersedia | Steak, tumis, yakiniku | Hubungi admin utk ≥10 kg |
| `PAHA` | Daging Paha / Rendang | Rp130.000 | 0,5 kg | Tersedia | Rendang, semur, dendeng | Tersedia harga langganan |
| `SENGKEL` | Sengkel (Shank) | Rp130.000 | 0,5 kg | Menipis | Soto, rawon, bakso | - |
| `SANDUNG` | Sandung Lamur (Brisket) | Rp115.000 | 0,5 kg | Tersedia | Soto betawi, rawon, sop | - |
| `TETELAN` | Tetelan Sapi | Rp75.000 | 0,5 kg | Habis | Kuah sop, bakso, soto | - |
| `TULANG` | Tulang Sop / Iga | Rp95.000 | 1 kg | Tersedia | Sop iga, konro, kaldu | - |
| `GILING` | Daging Giling | Rp135.000 | 0,5 kg | Tersedia | Bakso, burger, perkedel | Bisa request tanpa lemak |
| `HATI` | Hati Sapi | Rp85.000 | 0,5 kg | Tersedia | Sambal goreng, rendang | Stok mengikuti harian |

> Di bagian atas katalog yang dilihat pelanggan akan selalu ditampilkan label:  
> *`Update terakhir: [Tanggal & Jam]. Harga & berat timbangan aktual dikonfirmasi admin saat pemesanan.`*

### Contoh Alur Pencatatan Pesanan (Eceran)
Data yang dikumpulkan bot secara bertahap dan singkat:
1. **Pesanan daging & jumlah:** contoh `Daging paha 1 kg, Daging giling 0,5 kg`
2. **Permintaan potong/giling:** contoh `Potong rendang sedang / giling halus / utuh`
3. **Metode serah terima:**
   * `1` — Ambil di Lapak Pasar
   * `2` — Ambil di Gudang *(mengikuti jam operasional gudang)*
   * `3` — Diantar / Kurir *(minta alamat & patokan)*
4. **Waktu pengambilan/pengiriman:** `Hari ini` atau `Besok (Pre-Order)` + perkiraan jam
5. **Konfirmasi ringkasan** → tersimpan sebagai kode pesanan (misal `ORD-A1B2C3`) dan otomatis dikirim ke WhatsApp admin.

### Contoh Notifikasi Order Masuk ke WhatsApp Admin
```text
[ORDER BARU: ORD-A1B2C3]
Tipe: Eceran
Pelanggan: 62812xxxxxxx (Budi)
Pesanan: Daging paha 1 kg (potong rendang), Sengkel 0,5 kg (utuh)
Serah terima: Ambil di Lapak Pasar
Jadwal: Besok pagi (sekitar 07:00)
Catatan: Jangan terlalu berlemak

Estimasi awal: Rp195.000 (belum termasuk selisih timbangan/ongkir)

Perintah cepat:
BALAS ORD-A1B2C3 <pesan ke pelanggan>
SELESAI ORD-A1B2C3
```

### Contoh Perintah Admin Harian (Dari WA Pribadi Admin)
* `DAFTAR` — melihat seluruh daftar produk, harga, status stok, dan waktu update terakhir.
* `HARGA PAHA 135000` — mengubah harga per kg produk `PAHA`.
* `STOK TETELAN HABIS` — mengubah status stok (`TERSEDIA` / `MENIPIS` / `HABIS`).
* **Update banyak sekaligus (1 pesan):**
  ```text
  UPDATE
  PAHA 135000 TERSEDIA
  SENGKEL 130000 MENIPIS
  TETELAN 75000 HABIS
  ```
* `ORDER` — melihat daftar order yang masih menunggu konfirmasi/proses.
* `BALAS <KODE> <pesan>` — membalas pelanggan langsung melalui nomor toko.
* `CEK <KODE>` — melihat detail & status tiket/order.
* `SELESAI <KODE>` — menutup tiket/order dan mengaktifkan kembali bot untuk pelanggan tersebut.
* `BANTUAN` — menampilkan panduan perintah admin.

---

## 5. Gambaran Arsitektur Teknis (Menggunakan WAHA)

Sistem dijalankan dalam **1 server (Oracle Cloud Always Free — ARM Ampere)** menggunakan Docker Compose:

* **WAHA (`devlikeapro/waha`) — Engine `NOWEB`**
  * Berdasarkan dokumentasi resmi WAHA (`waha.devlike.pro`), engine `NOWEB` berkomunikasi langsung via WebSocket **tanpa menjalankan browser Chromium**, sehingga hemat RAM dan cocok dijalankan bersama backend dalam 1 server.
  * Sesi WhatsApp disimpan di Docker volume (`.sessions:/app/.sessions`) agar tidak perlu scan QR ulang setiap server restart.
  * Keamanan memakai `WAHA_API_KEY` (header `X-Api-Key`) untuk pengiriman pesan dan `WHATSAPP_HOOK_HMAC_KEY` (verifikasi header `X-Webhook-Hmac`, HMAC-SHA512 hex) untuk webhook masuk.
  * **Endpoint pengiriman pesan:** `POST /api/sendText` dengan payload `session`, `chatId` (format `628xxx@c.us`), dan `text`.
  * **Event webhook masuk:** `event: "message"` melalui `WHATSAPP_HOOK_URL` & `WHATSAPP_HOOK_EVENTS=message`.
  * Catatan teknis integrasi:
    * Abaikan pesan `fromMe: true`, pesan grup (`@g.us`), dan saluran (`@newsletter`).
    * Perhatikan dukungan format ID pengguna WhatsApp (`@c.us` maupun `@lid`) pada field `from` / `chatId`.
* **Backend FastAPI + SQLite** *(dikembangkan dari template yang sudah ada)*
  * Batas provider WhatsApp dirapikan agar kode tidak terkunci ke satu gateway (WAHA sebagai utama; mudah diganti ke Fonnte atau Meta Cloud API di masa depan).
  * Database SQLite menyimpan pelanggan, sesi, riwayat pesan, tiket/order, dan katalog produk harian (dengan backup rutin).
* **Groq AI (`qwen/qwen3.8-27b` — Free Tier)**
  * Hanya dipanggil untuk pertanyaan bebas di luar menu & kata kunci, sehingga hemat kuota API.

---

## 6. Estimasi Biaya Operasional

| Komponen | Estimasi Biaya / Bulan | Keterangan |
| :--- | :--- | :--- |
| **Server (Oracle Cloud Always Free — ARM)** | **Rp0** | 1 server untuk WAHA + Backend FastAPI + SQLite *(butuh kartu debit/kredit untuk verifikasi awal saja).* |
| **WhatsApp Gateway (WAHA Core)** | **Rp0** | Open source, tanpa watermark & tanpa batas kuota 1.000 pesan. |
| **AI Fallback (Groq Free Tier)** | **Rp0** | ~100 permintaan bebas/hari (cukup untuk tahap awal karena menu/katalog/order pakai rule-based). |
| **Database (SQLite)** | **Rp0** | Berjalan lokal di disk permanen server. |
| **Kartu SIM Nomor Toko** | **±Rp15.000–Rp35.000** *(sekali beli)* | Nomor khusus toko; nomor admin cukup pakai WA pribadi yang sudah ada. |
| **Total Operasional Bulanan** | **Rp0 / bulan** *(di luar kuota/masa aktif kartu SIM)* | Tanpa komisi per transaksi. |

> **Catatan Risiko Jujur:**  
> WAHA (sama seperti Fonnte/Wablas) bersifat *unofficial* (berbasis perangkat tertaut / scan QR). Risiko blokir nomor tetap ada jika disalahgunakan untuk spam/broadcast agresif ke nomor asing. Untuk balasan layanan pelanggan yang chat duluan, umumnya aman. Jika suatu saat transaksi sudah sangat besar dan toko ingin jaminan resmi tanpa risiko blokir, sistem dapat dimigrasikan ke **Meta WhatsApp Cloud API** (resmi).

---

## 7. Daftar Pertanyaan untuk Pemilik PD. Daging Sapi HE Bungsu

Silakan jawab poin-poin berikut agar kami bisa menyesuaikan chatbot tepat sesuai kondisi lapangan:

### A. Produk & Harga
1. Apa saja daftar **potongan daging / produk** yang dijual sehari-hari (termasuk jeroan, tulang, lemak, daging giling, dll.)?
2. Untuk masing-masing produk, berapa **minimal pembelian** untuk eceran (misal ¼ kg, ½ kg, atau 1 kg) dan apakah harga bisa berubah **per hari** atau mengikuti harga jagal mingguan?
3. Apakah ada produk yang **hanya tersedia hari tertentu** atau cepat habis paling pagi?
4. Bagaimana keterangan **saran masakan** yang ingin ditampilkan untuk tiap potongan (kalau ingin pelanggan terbantu memilih)?
5. Apakah harga di WhatsApp **sama** dengan harga di lapak pasar, atau ada catatan khusus (misal harga estimasi / tergantung timbangan)?

### B. Lokasi, Jam Operasional & Serah Terima
6. Di mana alamat lengkap (dan link Google Maps jika ada) untuk:
   * **Lapak Pasar:** ...
   * **Gudang:** ...
7. Apa **hari & jam operasional** masing-masing lokasi (dan apakah ada hari libur rutin)?
8. Untuk opsi **Ambil di Gudang**, ada syarat khusus (misal jam tertentu atau minimal berat)?
9. Untuk opsi **Diantar / Kurir**:
   * Area/kecamatan mana saja yang dilayani?
   * Pengantaran pakai kurir internal toko atau ojek online?
   * Apakah ada **minimal order** atau kisaran ongkir / gratis ongkir di jarak tertentu?
10. Kapan **batas jam (cut-off)** untuk pesan **hari ini**, dan mulai jam berapa pesanan otomatis diarahkan menjadi **Pre-Order besok**?

### C. Pemesanan, Timbangan & Pembayaran
11. Pilihan **request potongan / olahan** apa saja yang dilayani (misal: potong rendang, semur, soto, tipis/slice, giling halus/kasar, pisah lemak)?
12. Bagaimana kebijakan toko jika **berat timbangan aktual sedikit selisih** dari pesanan pelanggan?
13. Metode pembayaran apa saja yang diterima (Transfer bank apa + atas nama siapa, QRIS, COD/bayar di tempat)?
14. Apakah pesanan tertentu (misal di atas nominal/kg tertentu atau Pre-Order besok) **wajib DP** terlebih dahulu?
15. Bagaimana aturan **pembatalan atau perubahan jadwal** pesanan?

### D. Pelanggan Usaha / Langganan (B2B)
16. Kategori usaha apa saja yang biasa/ditargetkan menjadi langganan (warung, rumah makan, katering, hajatan, reseller)?
17. Mulai **berapa kg** (atau syarat apa) seorang pembeli dianggap harga grosir/usaha?
18. Apakah informasi harga grosir ingin **dirahasiakan** (langsung diarahkan ke admin) atau ditampilkan rentangnya?
19. Apakah untuk langganan rutin bisa pesan **jadwal tetap** (misal tiap subuh/mingguan) atau sistem pembayaran khusus?

### E. Operasional Admin & Nomor WhatsApp
20. Berapa **nomor admin** yang akan menerima notifikasi order dan melakukan update harga/stok? (Mohon informasikan nama & nomor WhatsApp masing-masing.)
21. Siapa yang biasanya melakukan update harga/stok harian, dan **kira-kira jam berapa** update itu paling pas dilakukan?
22. Saat ada pesan pelanggan masuk di **luar jam operasional**, balasan seperti apa yang diinginkan (tetap boleh catat Pre-Order besok, atau cukup info akan dibalas saat buka)?
23. Apakah toko sudah punya **nomor WhatsApp khusus toko** (untuk dihubungkan ke chatbot), atau akan menyiapkan kartu baru?
24. Gaya bahasa apa yang paling cocok dengan pelanggan toko (misal: ramah & formal *"Kak/Bapak/Ibu"*, atau santai akrab khas langganan pasar)?

### F. Aset Pendukung (Opsional)
25. Apakah ada **foto produk / daftar harga bergambar / link katalog / akun Instagram** yang ingin dibagikan lewat link?
26. Apakah ada **hal yang dilarang/sensitif** (misal: tidak menerima komplain lewat jam X, tidak melayani potong tertentu, atau tidak menyebutkan nama jagal)?

---

## 8. Langkah Selanjutnya

1. Diskusikan & kumpulkan jawaban **Bagian 7** bersama pemilik PD. Daging Sapi HE Bungsu.
2. Siapkan akun **Oracle Cloud Always Free** (lihat panduan terpisah) serta 1 nomor WhatsApp khusus toko.
3. Finalisasi desain teknis & skema data berdasarkan jawaban pemilik.
4. Pengembangan chatbot dari template yang ada (migrasi ke WAHA + katalog & order SQLite + perintah admin harian).
5. Uji coba internal → uji coba terbatas dengan beberapa pelanggan langganan → peluncuran penuh.
