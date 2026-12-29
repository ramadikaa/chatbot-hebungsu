# Panduan Daftar Oracle Cloud Always Free
### (Untuk Hosting WAHA + Backend FastAPI + SQLite Rp0/bulan)

Panduan ini disusun agar Anda bisa mendapatkan **1 server Linux gratis permanen** dengan kapasitas cukup lega untuk menjalankan **WAHA (`NOWEB`) + Backend FastAPI + SQLite** dalam satu server.

---

## 1. Yang Perlu Disiapkan Sebelum Mendaftar

1. **Email aktif** (belum pernah dipakai daftar Oracle Cloud).
2. **Nomor HP aktif** untuk menerima kode OTP.
3. **Kartu Debit/Kredit fisik** (Visa/Mastercard) yang mendukung **transaksi online internasional**:
   * *Tidak bisa* memakai kartu virtual sekali pakai / prepaid tertentu.
   * Siapkan saldo kecil (setara ±Rp20.000–Rp30.000) hanya untuk verifikasi/otorisasi sementara — **tidak akan ditagih** selama tetap di layanan *Always Free*.
4. **Data nama & alamat asli** yang cocok dengan kartu bank (ketidaksesuaian alamat/nama adalah alasan tersering pendaftaran ditolak sistem).

---

## 2. Langkah Pendaftaran Akun

1. Buka situs resmi: **https://www.oracle.com/cloud/free/** lalu klik **Start for free**.
2. Isi **Country** (`Indonesia`), **First Name**, **Last Name**, dan **Email**.
3. Lakukan verifikasi email melalui tautan yang dikirim Oracle ke inbox Anda.
4. Buat **Password** yang kuat, lalu isi:
   * **Cloud Account Name** (contoh: `hebungsu-bot`).
   * **Home Region — INI BAGIAN PALING PENTING!**
     * **Semua resource Always Free (termasuk VM ARM gratis) HANYA bisa dibuat di Home Region ini**, dan **tidak bisa diubah** setelah akun aktif.
     * Pilih region terdekat yang Anda inginkan (misalnya **Singapore** `ap-singapore-1` atau **Batam** `ap-batam-1` jika tersedia di pilihan).
     * *Catatan:* Region populer seperti Singapore terkadang lebih sering penuh (*out of host capacity*) saat membuat VM ARM. Region yang lebih baru/sepi biasanya lebih mudah mendapatkan slot ARM.
5. Isi **alamat lengkap**, nomor HP, dan lakukan **verifikasi OTP**.
6. Tambahkan **metode verifikasi pembayaran** (kartu debit/kredit fisik).
   * Oracle akan melakukan pengecekan sementara (nominal kecil) dan mengembalikannya.
   * Selama Anda **tidak mengklik "Upgrade to Paid Account"**, akun Anda aman di mode gratis.
7. Centang persetujuan lalu klik **Start my free trial**.
8. Tunggu email konfirmasi akun aktif (biasanya beberapa menit, kadang hingga beberapa jam).

> **Penting:** Masa *Free Trial* (30 hari kredit awal) akan habis otomatis setelah 30 hari, **tetapi resource berlabel `Always Free` tetap gratis selamanya** dan tidak akan menagih kartu Anda.

---

## 3. Membuat Server (VM) ARM Ampere Gratis

> **Jangan salah pilih VM!**  
> * ❌ `VM.Standard.E2.1.Micro` (AMD) hanya **1 GB RAM** → terlalu mepet untuk WAHA + FastAPI.  
> * ✅ **`VM.Standard.A1.Flex` (ARM Ampere)** → jatah gratis total hingga **4 OCPU & 24 GB RAM** + **200 GB Block Volume** → sangat lega untuk WAHA + FastAPI + SQLite.

Langkah membuat VM:
1. Login ke **Oracle Cloud Console**.
2. Buka menu **Compute → Instances → Create instance**.
3. Beri nama, misalnya `hebungsu-chatbot`.
4. Di bagian **Placement**, biarkan default (Availability Domain 1).
5. Di bagian **Image and shape**:
   * **Image:** klik *Edit* → pilih **Canonical Ubuntu 24.04** (atau **22.04**) versi **ARM64/aarch64**.
   * **Shape:** klik *Change shape* → pilih **Ampere** → centang **`VM.Standard.A1.Flex`**.
   * Atur resource dengan aman di bawah kuota Always Free:
     * Rekomendasi awal: **2 OCPU** dan **6 GB – 12 GB RAM** *(masih jauh di bawah batas 4 OCPU / 24 GB).*
6. Di bagian **Networking**:
   * Pastikan opsi **Assign a public IPv4 address** aktif.
7. Di bagian **Add SSH keys**:
   * Pilih **Generate a key pair for me**.
   * Klik **Save Private Key** (file `.key`) dan **Save Public Key** (file `.pub`). **Simpan file `.key` dengan aman**, jangan dibagikan!
8. Di bagian **Boot volume**:
   * Biarkan default atau naikkan ke **50 GB – 100 GB** (batas total Always Free storage adalah **200 GB**).
9. Pastikan muncul label/status **`Always Free-eligible`**.
10. Klik **Create**.

---

## 4. Jika Muncul Error *"Out of host capacity"*

Error ini sangat umum di tier gratis ARM dan berarti slot perangkat keras di region/AD tersebut sedang penuh sementara:
1. Coba ganti **Availability Domain** (jika region Anda punya lebih dari 1 AD).
2. Coba ubah ukuran sementara (misalnya **1 OCPU / 6 GB RAM** dulu, atau **2 OCPU / 8 GB RAM**).
3. Coba lagi di jam sepi (misalnya pagi dini hari waktu server region tersebut).
4. Pastikan Anda tetap di **Free Account** — jangan langsung upgrade berbayar kecuali Anda memang sengaja ingin *Pay As You Go* (tetap punya batas gratis, tapi berisiko kena tagihan kalau salah konfigurasi).

---

## 5. Checklist Keamanan & Anti-Tagihan

* **Jangan klik "Upgrade"** jika Anda ingin kepastian 0% risiko tagihan.
* **Cek Firewall / Security List** di Oracle Cloud Console (`Networking → Virtual Cloud Networks → Subnet → Security Lists`):
  * Buka hanya yang diperlukan:
    * `22` (SSH — sebaiknya dibatasi ke IP Anda bila memungkinkan)
    * `80` / `443` (HTTP/HTTPS jika backend memakai domain/reverse proxy)
  * **Jangan membuka port `3000` (WAHA) ke publik (`0.0.0.0/0`).** Biarkan WAHA dan FastAPI berkomunikasi di jaringan internal Docker.
* **Gunakan `WHATSAPP_DEFAULT_ENGINE=NOWEB`** di WAHA agar hemat RAM dan stabil.
* **Selalu mount volume `.sessions`** di Docker agar sesi QR WhatsApp tidak hilang saat restart.
* **Backup file `data/chatbot.db` secara berkala** (script backup sudah tersedia di project ini).

---

## 6. Persiapan Singkat Setelah VM Aktif

Login lewat SSH dari komputer Anda:
```powershell
ssh -i "C:\path\ke\ssh-key-anda.key" ubuntu@IP_PUBLIK_VM
```

Lalu pasang Docker & Docker Compose serta buka firewall lokal hanya untuk port yang dibutuhkan. Setelah kode chatbot selesai dibangun, kita akan menyiapkan file `docker-compose.yml` yang menjalankan:
1. Container `waha` (`devlikeapro/waha`, engine `NOWEB`, `WAHA_API_KEY`, `WHATSAPP_HOOK_URL` mengarah ke container backend internal, `WHATSAPP_HOOK_HMAC_KEY`, volume `.sessions`).
2. Container `chatbot-api` (FastAPI + SQLite dengan volume persisten `data/` & `knowledge/`).

---

### Referensi Resmi
* Oracle Cloud Free Tier: https://www.oracle.com/cloud/free/
* Dokumentasi Always Free Resources: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
* Dokumentasi Resmi WAHA: https://waha.devlike.pro/docs/overview/quick-start/
