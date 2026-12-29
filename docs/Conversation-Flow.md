# CONVERSATION FLOW
## WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

**Versi:** 2.0 – Draft  
**Status:** Draft (Menunggu Data Asli Toko)  
**Tampilan Visual & Mockup Chat:** lihat [Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html](Dummy-Alur-Chatbot-PD-Daging-Sapi-HE-Bungsu.html)

---

## 1. Urutan Prioritas Pemrosesan Pesan

Setiap pesan masuk diproses berurutan (mengutamakan **Rule-Based** agar AI tetap ringan & gratis):

1. **Validasi & Deduplikasi** — abaikan `fromMe`, grup `@g.us`, newsletter `@newsletter`, dan duplikat `processed_messages`.
2. **Cek Admin Whitelist** — jika pengirim ada di `ADMIN_NUMBERS`, jalankan perintah Admin (`DAFTAR`, `HARGA`, `STOK`, `UPDATE`, `PROMO`, `ORDER`, `BALAS`, `CEK`, `SELESAI`, `BANTUAN`).
3. **Cek Tiket/Order Aktif** — jika pelanggan sedang memiliki tiket `waiting_admin`/`in_progress`, **bot berhenti otomatis** dan meneruskan pesan ke WA Admin.
4. **Cek Perintah Global** — `BATAL` (keluar dari alur order), `MENU`/`START`/salam (tampil menu 1–8), `ADMIN` (buka tiket manual).
5. **Cek State Alur Order Aktif** — jika `sessions.flow_state` sedang berjalan (`order_items`, `order_cut`, `order_fulfillment`, `order_schedule`, `order_confirm`, `b2b_inquiry`), tangani langsung oleh `OrderService` *(0 token AI)*.
6. **Intent Router (Rule-Based)** — cocokkan angka `1–8` atau kata kunci (`harga`, `katalog`, `pesan`, `grosir`, `lokasi`, `bayar`, `promo`, nama produk).
7. **AI Fallback Ringan (Groq)** — hanya jika pesan tidak cocok dengan seluruh aturan di atas (`UNKNOWN`) dan `AI_ENABLED=true`.

---

## 2. Menu Utama (1–8)

```text
Waalaikumsalam / Halo! Selamat datang di PD. Daging Sapi HE Bungsu.

Ada yang bisa dibantu hari ini?
Silakan pilih menu:

1. Lihat Katalog & Harga Hari Ini
2. Pesan Daging (Eceran / PO Besok)
3. Pesan Jumlah Besar / Usaha
4. Lokasi & Jam Buka (Lapak & Gudang)
5. Cara Pesan, Antar & Pembayaran
6. Promo Hari Ini
7. Tanya Seputar Daging & Masakan
8. Hubungi Admin

Ketik angka (1–8) atau langsung tulis pertanyaan.
```

---

## 3. Alur Fitur Pelanggan

### 3.1 Menu `1` / `HARGA` / `KATALOG`
- Membaca seluruh baris `products` (`is_active = 1`) dari SQLite + timestamp `MAX(updated_at)`.
- Menampilkan ikon status: 🟢 Tersedia, 🟡 Menipis, 🔴 Habis + harga/kg + min. beli.
- Menampilkan catatan wajib: *"Harga & berat timbangan asli dikonfirmasi admin saat pemesanan."*
- Menawarkan shortcut: ketik **`2`** untuk langsung pesan atau **`3`** untuk grosir/usaha.

### 3.2 Menu `2` / `PESAN` — Pencatatan Order Eceran (4 Langkah)
*(Pelanggan dapat mengetik **`BATAL`** kapan saja.)*

| Step | `flow_state` | Pertanyaan Bot | Data Disimpan |
|---|---|---|---|
| 1/4 | `order_items` | *"Mau pesan daging apa & berapa kg? Contoh: Daging paha 1 kg, Sengkel 0,5 kg"* | `items_text` (+ parsing estimasi jika cocok nama produk) |
| 2/4 | `order_cut` | *"Ada permintaan potong atau giling? (utuh, rendang, semur, soto, tipis, giling halus, pisah lemak)"* | `cut_notes` |
| 3/4 | `order_fulfillment` | *"Mau serah terima lewat mana? 1. Lapak Pasar, 2. Gudang, 3. Diantar (tulis alamat & patokan)"* | `fulfillment_method`, `delivery_address` |
| 4/4 | `order_schedule` | *"Untuk kapan? 1. Hari ini, 2. Besok (PO) + perkiraan jam."* *(Jika lewat jam cut-off, bot sarankan otomatis PO Besok.)* | `schedule_type`, `schedule_note` |
| Konfirmasi | `order_confirm` | Tampilkan ringkasan lengkap + estimasi awal. Minta balas **`YA`**, **`UBAH`**, atau **`BATAL`**. | Jika `YA` → buat baris `orders` (`ORD-xxx`) + `admin_tickets` (`waiting_admin`) + kirim notif ke WA Admin + pause bot |

### 3.3 Menu `3` / `GROSIR` — Pesanan Jumlah Besar / Usaha (B2B)
- `flow_state = b2b_inquiry`: bot menanyakan singkat jenis usaha/acara, bagian daging & perkiraan kg, dan kebutuhan sekali/rutin.
- Begitu pelanggan membalas → simpan sebagai tiket (`TKT-xxx`) / order (`buyer_type = 'b2b'`), kirim notifikasi ke Admin, pause bot otomatis.

### 3.4 Menu `4` / `LOKASI`
- Menampilkan alamat & jam buka **Lapak Pasar** dan **Gudang** dari `knowledge/company.json` + pengingat ambil di gudang perlu konfirmasi admin.

### 3.5 Menu `5` / `BAYAR`
- Menampilkan ringkasan cara pesan, opsi antar (kurir toko/ojol), metode bayar (transfer/QRIS/COD), serta batas jam (cut-off) pesan hari ini vs PO besok.

### 3.6 Menu `6` / `PROMO`
- Membaca promo aktif di tabel `promos`:
  - **Jika ada:** tampilkan isi promo + tanggal update + ajakan ketik `2` untuk pesan.
  - **Jika kosong:** *"Saat ini belum ada promo khusus hari ini. Anda tetap bisa cek harga terbaru (ketik 1) atau tanya harga grosir/usaha ke admin (ketik 3)."*

### 3.7 Menu `7` / Pertanyaan Bebas (AI Fallback)
- Hanya dipanggil untuk pertanyaan di luar aturan (contoh: *"daging yang empuk buat rendang apa ya?"*).
- AI dibatasi aturan ketat: hanya boleh menyebut harga/status stok/jam buka yang ada di konteks, tidak boleh menjanjikan stok pasti atau mengklaim pesanan sudah berhasil diproses.

### 3.8 Menu `8` / `ADMIN`
- Membuat/memakai ulang tiket aktif (`TKT-xxx`), mengirim notifikasi ke WA Admin, bot berhenti otomatis sementara.

### 3.9 Chat di Luar Jam Operasional
- Saat waktu server berada di luar jam buka toko, sapaan awal tetap sopan menyebutkan toko sedang tutup + jam buka besok, tetapi **tetap mengizinkan** pelanggan melihat katalog (`1`), promo (`6`), dan mencatat **PO Besok** (`2`).

---

## 4. Alur Perintah Admin (WA Pribadi)

| Perintah | Contoh | Respons Bot ke Admin |
|---|---|---|
| `DAFTAR` | `DAFTAR` | Daftar semua produk + kode + harga + status + waktu update terakhir |
| `HARGA` | `HARGA PAHA 135000` | Konfirmasi harga baru & jam update |
| `STOK` | `STOK SENGKEL HABIS` | Konfirmasi status baru (`TERSEDIA`/`MENIPIS`/`HABIS`) |
| `UPDATE` | `UPDATE` *(newline)* `PAHA 135000 TERSEDIA` | Ringkasan jumlah produk berhasil diupdate & baris yang gagal (jika salah ketik) |
| `PROMO` | `PROMO Paket Rendang 2 kg Rp250.000!` | Konfirmasi promo aktif berhasil dipasang |
| `PROMO HAPUS` | `PROMO HAPUS` | Konfirmasi promo dinonaktifkan |
| `ORDER` | `ORDER` | Daftar kode order/tiket aktif + nama/nomor + ringkasan singkat |
| `BALAS` | `BALAS ORD-A1B2C3 Stok aman, ongkir Rp12.000` | Pesan dikirim ke pelanggan lewat WA toko; status tiket → `in_progress` |
| `CEK` | `CEK ORD-A1B2C3` | Detail status, admin penanggung jawab, & ringkasan order |
| `SELESAI` | `SELESAI ORD-A1B2C3` | Tutup tiket/order & kirim notif penutup ke pelanggan; **bot aktif lagi** |
| `BANTUAN` | `BANTUAN` | Daftar seluruh perintah admin |

*(Catatan: perbaikan bug template lama — `bot_config.json` menggunakan `"id"` sedangkan `conversation_service.py` membaca `"number"`; pada v2.0 diseragamkan.)*

---

## 5. Variasi Respons Alami (0 Token AI)

Agar balasan *rule-based* tidak terasa kaku seperti template robot tanpa memakan kuota AI:

1. **Bank Variasi Kalimat (`knowledge/bot_config.json`):**
   - Sediakan **3–5 variasi** kalimat untuk pesan yang sering muncul (sapaan pembuka, pengantar katalog, ajakan pesan, promo kosong, konfirmasi order, pesan luar jam buka, penutup/terima kasih, dan *fallback*).
   - Pilih secara acak, tetapi simpan index variasi terakhir pada `sessions.context_json` agar **tidak mengulang kalimat yang sama persis berturut-turut** dalam satu sesi.
2. **Sapaan Kontekstual (Waktu + Nama):**
   - Sesuaikan salam otomatis berdasarkan jam `Asia/Jakarta` (`pagi` / `siang` / `sore` / `malam`).
   - Gunakan `customers.display_name` bila tersedia di profil WhatsApp (contoh: *"Halo Kak Budi"*, atau sapaan netral bila kosong).
3. **Konsistensi Data Tetap Dijaga:**
   - Hanya kalimat **pembuka, transisi, dan penutup** yang divariasikan.
   - Struktur **Menu 1–8, angka harga, status stok, ringkasan pesanan, dan kode `ORD-xxx` / `TKT-xxx`** wajib tetap rapi dan konsisten.
4. **Efek "Sedang Mengetik..." Opsional (WAHA):**
   - Sebelum mengirim balasan pelanggan, backend dapat memanggil `POST /api/startTyping` (`{ "session", "chatId" }`) → jeda singkat **1–1,5 detik** → `POST /api/stopTyping` → `POST /api/sendText` agar ritme balasan terasa alami.

