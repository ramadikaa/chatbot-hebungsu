# Desain: Konfirmasi Harga Pasti, Tagihan Transfer/COD & Notifikasi Order

**Tanggal:** 2026-12-29  
**Proyek:** PD. Daging Sapi HE Bungsu  
**Ukuran:** Perubahan kecil–menengah  
**Status:** Menunggu persetujuan

---

## 1. Tujuan & Alasan
Sebelumnya, tombol **Konfirmasi** di Admin UI hanya mengubah status di database tanpa mengirim tagihan atau nomor rekening ke pelanggan, admin belum bisa menetapkan harga pasti (timbangan aktual & ongkir) tanpa mengetik, dan belum ada penanda pembayaran **Lunas (Transfer)** vs **COD**. Pemilik toko juga ingin langsung mendapat notifikasi baik di **WhatsApp pribadi** maupun saat membuka **Admin UI (`/admin`)** setiap ada order baru masuk.

## 2. Target, Non-Target & Anti-Target
- **Target:**
  - Setiap order baru (`YA`) mengirim notifikasi instan ke WA Admin dan memunculkan notifikasi di `/admin` saat terbuka.
  - Admin menetapkan **Harga Daging** (dan **Ongkir** khusus pesanan *Diantar*) dengan tombol **`-` dan `+`** tanpa mengetik angka.
  - Saat admin menekan **Konfirmasi** (di UI atau lewat perintah WA `KONFIRMASI`), bot otomatis mengirim **ringkasan pembayaran + nomor rekening transfer / QRIS / info COD** ke WA pelanggan.
  - Bukti transfer pelanggan diteruskan ke WA Admin; admin menekan **`Sudah Bayar`** atau **`COD`**, order langsung berstatus **Selesai** (`completed`, Opsi B) dan masuk tab **Penjualan** memakai **`final_total`**.
- **Non-Target:**
  - Tidak membuat payment gateway / verifikasi mutasi bank otomatis.
  - Tidak membuat inbox chat penuh di Web Admin UI.
  - Tidak memakai layanan push eksternal (Firebase/OneSignal).
- **Anti-Target:**
  - Jangan menghapus atau merusak data order lama di `data/chatbot.db`.
  - Jangan mem-pause bot untuk order eceran (`O-x`).
  - Jangan mengganti sumber rekening transfer ke tempat terpisah (tetap baca dari `knowledge/company.json`).

## 3. Batasan
- Target biaya operasional tetap **Rp0/bulan** (lokal FastAPI + SQLite + WAHA, zero CDN).
- Data di `knowledge/company.json` masih data contoh sampai pemilik toko memberi nomor rekening asli.
- Jika `whatsapp_provider` belum terkonfigurasi/gagal kirim saat admin klik **Konfirmasi** di UI, status order tetap tersimpan dan UI menampilkan peringatan jelas (bukan gagal diam-diam).

## 4. Pendekatan yang Dipertimbangkan
1. **Pendekatan 1 — Kolom SQLite baru + Polling ringan 10 detik *(Dipilih)*:**  
   Menambah kolom pembayaran lewat migrasi idempoten (`ALTER TABLE` jika belum ada) dan melakukan polling ringan tiap 10 detik dari `/admin` ke endpoint alert ringan. Stabil di HP/Tailscale, nol dependensi baru, sangat ringan. Jeda notif UI maks. ~10 detik (notif WA tetap instan).
2. **Pendekatan 2 — SSE / WebSocket real-time *(Tidak dipilih)*:**  
   Notif <1 detik, tetapi lebih rentan putus-sambung saat layar HP terkunci atau lewat tunnel/proxy dan menambah kompleksitas state koneksi.

## 5. Rancangan yang Disepakati
- **Alur Status Order (Opsi B — Langsung Selesai):**
  - `waiting_confirmation` → *(admin atur harga pasti + Konfirmasi)* → `confirmed` (`payment_status = 'unpaid'`, tagihan + rekening terkirim ke WA pelanggan)
  - `confirmed` → *(admin cek bukti transfer / terima tunai)* → `completed` (`payment_status = 'paid'` untuk **`Sudah Bayar`**, atau `payment_status = 'cod'` untuk **`COD`**).
  - Pembatalan (`cancelled`) tetap tersedia sebelum selesai.
- **Skema `orders` (migrasi idempoten aman):**
  - `final_subtotal INTEGER` — harga daging aktual (Rp)
  - `shipping_fee INTEGER NOT NULL DEFAULT 0` — ongkir (Rp, 0 jika bukan *Diantar*)
  - `final_total INTEGER` — `final_subtotal + shipping_fee`
  - `payment_status TEXT NOT NULL DEFAULT 'unpaid'` (`'unpaid'`, `'paid'`, `'cod'`)
  - `confirmed_at DATETIME`
  - `paid_at DATETIME`
  - Order lama tetap aman; tab **Penjualan** memakai `COALESCE(final_total, estimated_total)`.
- **Input Harga Pasti di UI (Opsi 2 — Stepper Tanpa Ketik):**
  - Kartu/modal **Konfirmasi Order** menampilkan tombol `- / +` (tidak ada `<input>` ketik):
    - **Harga Daging** (mulai dari `estimated_total` bila ada, atau `0` untuk promo/B2B): `[-10rb] [-5rb] [-1rb]` **`Rp...`** `[+1rb] [+5rb] [+10rb]`, ditambah baris tombol cepat `[+50rb] [+100rb]` saat nilainya masih kecil / order tanpa estimasi.
    - **Ongkir** *(hanya tampil jika `fulfillment_method == 'delivery'`)*: `[-5rb] [-1rb]` **`Rp...`** `[+1rb] [+5rb]`.
    - Baris ringkasan **Total Tagihan: `Rp(subtotal + ongkir)`** + tombol **`Konfirmasi & Kirim Tagihan`**.
- **Pesan Tagihan ke WA Pelanggan (sumber: `knowledge/company.json`):**
  - Menyertakan kode order (`O-x`), daftar pesanan & potong/giling, metode serah terima, rincian **Harga Daging** (+ **Ongkir** bila Diantar), **Total Bayar**, serta info rekening **Transfer Bank**, **QRIS**, dan **Tunai/COD** dari `company.json`.
  - Mengarahkan pelanggan mengirim foto bukti transfer langsung di chat ini (otomatis diteruskan ke WA Admin) atau bayar COD sesuai kesepakatan.
- **Perintah WA Admin Baru:**
  - `KONFIRMASI <KODE> <HARGA_DAGING> [ONGKIR]` — simpan harga pasti, ubah status ke `confirmed`, kirim tagihan + rekening ke WA pelanggan, balas ringkasan ke admin.
  - `LUNAS <KODE>` *(alias: `SUDAH BAYAR <KODE>`)* — tandai `completed` + `payment_status='paid'` (+ kirim notif terima kasih ke pelanggan).
  - `COD <KODE>` — tandai `completed` + `payment_status='cod'` (+ kirim notif konfirmasi singkat ke pelanggan).
- **Notifikasi Order Baru:**
  - **WhatsApp Admin:** instan saat pelanggan mengetik `YA` (format notif diperbarui dengan hint perintah `KONFIRMASI O-x <harga> [ongkir]`).
  - **Admin UI (`/admin`):** endpoint ringan `GET /admin/api/alerts` (mengembalikan `latest_order_id`, `waiting_orders`, `active_orders`, `latest_order_preview`), di-poll tiap **10 detik**. Saat terdeteksi order baru masuk (`latest_order_id > lastSeenOrderId`):
    - Muncul banner/toast notif jelas di layar + badge angka terupdate otomatis + data daftar order di-refresh.
    - Suara *beep* lembut opsional via Web Audio API (tanpa file audio eksternal) dengan tombol toggle suara di topbar.
    - Notifikasi browser (`Notification API`) opsional jika pengguna mengaktifkan.

## 6. Keputusan Teknis Tambahan (Ditetapkan Builder)
- **Kompatibilitas nilai min:** Harga daging dan ongkir tidak boleh negatif (`>= 0`); tombol `-` otomatis berhenti di `0` (tidak minus). Tombol **Konfirmasi & Kirim Tagihan** nonaktif jika `final_subtotal == 0` agar admin tidak tidak sengaja mengirim tagihan Rp0.
- **Pesan WA saat `Sudah Bayar` / `COD`:** Saat admin menandai `LUNAS` / `COD` (dari UI maupun WA), kirim pesan singkat & sopan ke pelanggan (opsional best-effort; jika WA provider belum aktif, transaksi di DB tetap sukses dan UI memberi info).
- **Pesan WA saat order `confirmed` di UI:** Pakai `whatsapp_provider` melalui `dependencies` (sama dengan `AdminService`), plus helper `send_payment_bill(order, customer)`.
- **Label tab Penjualan:** Kartu KPI & riwayat menampilkan label **`Total Pasti`** jika sudah dikonfirmasi, atau **`Estimasi`** jika belum (untuk kompatibilitas order lama). Menampilkan badge **`Lunas`** / **`COD`** / **`Belum Bayar`**.
- **Notifikasi browser:** Default tidak memaksa popup izin saat load; sediakan tombol ikon lonceng/suara kecil di topbar bila admin ingin mengaktifkan bunyi & notif browser.
- **Migrasi DB:** Dipanggil otomatis di `initialize_database()` dan saat startup FastAPI (`main.py`), sehingga aman baik untuk DB baru maupun `data/chatbot.db` yang sudah ada.
