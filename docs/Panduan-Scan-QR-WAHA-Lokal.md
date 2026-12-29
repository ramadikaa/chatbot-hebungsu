# Panduan Menjalankan WAHA + Chatbot Secara Lokal (Scan QR)

Panduan ini dipakai nanti **begitu nomor WhatsApp khusus toko sudah siap**.

---

## 1. Lengkapi `app/.env`
Pastikan baris berikut sudah terisi (boleh buat nilai acak sendiri untuk `WAHA_API_KEY` dan `WAHA_WEBHOOK_HMAC_KEY`):

```env
APP_NAME=PD. Daging Sapi HE Bungsu WhatsApp Chatbot
WHATSAPP_PROVIDER=waha
WAHA_BASE_URL=http://waha:3000
WAHA_SESSION=default
WAHA_API_KEY=ganti_api_key_acak_minimal_16_karakter
WAHA_WEBHOOK_HMAC_KEY=ganti_hmac_secret_acak_minimal_16_karakter

ADMIN_NUMBERS=628XXXXXXXXXX
AI_ENABLED=true
GROQ_API_KEY=isi_api_key_groq_anda
```

*(Ganti `ADMIN_NUMBERS` dengan nomor WhatsApp pribadi pemilik/admin tanpa tanda `+` atau spasi. Bisa lebih dari 1 nomor, pisah koma.)*

---

## 2. Jalankan Docker Compose
Buka PowerShell di folder proyek, pastikan **Docker Desktop** sudah menyala, lalu jalankan:

```powershell
docker compose up -d --build
```

Cek status kedua container (`he-bungsu-waha` dan `he-bungsu-chatbot-api`):

```powershell
docker compose ps
```

Cek backend sehat: buka **http://localhost:8000/health** (harus muncul `{"status":"ok","service":"pd-daging-sapi-he-bungsu-chatbot"}`).

---

## 3. Scan QR Nomor WhatsApp Toko
> **Checklist Anti-Blokir Sebelum Dipakai Jualan:**
> * Gunakan **WhatsApp Business** (pasang foto profil, bio, alamat lapak & jam buka **PD. Daging Sapi HE Bungsu**).
> * **Hangatkan (*warm-up*) nomor baru** selama beberapa hari (chat normal dengan keluarga/admin) — jangan kartu baru langsung dipasangi bot ramai.
> * Pastikan **WA pribadi Admin sudah menyimpan & pernah chat duluan** dengan nomor toko agar notif order tidak dianggap spam.
> * Hindari sering logout / scan QR ulang atau pindah-pindah IP server terlalu sering.
> * Jangan dipakai untuk **broadcast massal** ke nomor asing.

1. Buka **http://localhost:3000/** (Swagger / Dashboard WAHA — hanya bisa diakses dari komputer ini).
2. Jika diminta API key, masukkan nilai `WAHA_API_KEY` dari `app/.env`.
3. Mulai session **`default`**, lalu tampilkan QR code.
4. Di HP nomor khusus toko: buka **WhatsApp → Perangkat Tertaut → Tautkan Perangkat → Scan QR**.
5. Tunggu status session menjadi **`WORKING`**.

*(Sesi tersimpan di folder `.sessions/`, jadi tidak perlu scan QR ulang saat restart.)*

---

## 4. Uji Coba Pertama
1. **Dari HP lain (sebagai pelanggan):** kirim **`Halo`** ke nomor toko → muncul Menu `1–8`.
2. **Dari HP admin (`ADMIN_NUMBERS`):** kirim **`DAFTAR`** → muncul daftar produk, harga & status stok.
3. Coba alur **`2`** (pesan eceran 4 langkah → `YA`) → notif **`ORDER BARU: ORD-xxx`** masuk ke HP admin!
4. Balas dengan **`BALAS ORD-xxx ...`** lalu tutup dengan **`SELESAI ORD-xxx`**.

---

## 5. Perintah Berguna
* Lihat log chatbot: `docker compose logs -f chatbot-api`
* Lihat log WAHA: `docker compose logs -f waha`
* Matikan sementara: `docker compose down`
* Backup database: `python -m scripts.backup_database`
