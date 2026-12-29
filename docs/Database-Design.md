# DATABASE DESIGN
## WhatsApp Chatbot — PD. Daging Sapi HE Bungsu

**Versi:** 2.0  
**Status:** Draft  
**Database Dinamis:** SQLite (`data/chatbot.db`)  
**Knowledge Base Statis:** JSON (`knowledge/*.json`)

---

## 1. Strategi Pemisahan Data (SQLite vs JSON)

Prinsip utama: **data yang sering berubah (harian/per transaksi) disimpan di SQLite**, sedangkan **profil statis toko disimpan di JSON**.

| Media | Isi Data | Alasan |
|---|---|---|
| **SQLite** | `customers`, `sessions`, `messages`, `admin_tickets`, `processed_messages` *(bawaan template)* + **`products`**, **`orders`**, **`promos`** *(baru)* | Bisa diupdate langsung lewat perintah WhatsApp Admin tanpa edit file manual dan mencatat waktu *update terakhir*. |
| **JSON** | `company.json` (nama toko, alamat & jam buka Lapak & Gudang, metode bayar, cut-off PO), `bot_config.json` (teks sambutan, menu 1–8, pesan luar jam buka), `faq.json` (FAQ umum toko daging) | Jarang berubah; mudah dibaca cepat oleh rule-based dan AI fallback. |

> File JSON lama khusus Travel Agent (`packages.json`, `prices.json`, `schedules.json`, `facilities.json`, `catalogs.json`) **dihapus/diarsipkan** saat migrasi kode.

---

## 2. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    customers ||--o{ sessions : has
    customers ||--o{ admin_tickets : creates
    customers ||--o{ orders : places
    customers ||--o{ messages : exchanges
    sessions ||--o{ messages : groups
    sessions ||--o{ admin_tickets : originates
    sessions ||--o{ orders : originates
    admin_tickets ||--o{ messages : tracks
    admin_tickets ||--o{ orders : links
    messages ||--o| processed_messages : deduplicates
```

*(Tabel `products` dan `promos` berdiri sendiri sebagai master katalog harian & banner promo yang dikelola Admin.)*

---

## 3. Tabel Bawaan Template (Dipertahankan + 1 Catatan Kecil)

1. **`customers`** — `id`, `phone_number` (UNIQUE), `display_name`, `wa_chat_id` *(tambahan opsional untuk menyimpan format `@c.us` atau `@lid` dari WAHA)*, `first_seen_at`, `last_seen_at`, `created_at`, `updated_at`.
2. **`sessions`** — `id`, `customer_id`, `status` (`active`|`expired`), `current_intent`, `flow_state` *(dipakai untuk langkah order: `order_items`, `order_cut`, `order_fulfillment`, `order_schedule`, `order_confirm`, `b2b_inquiry`)*, `context_json` *(menyimpan draft order sementara selama pengisian 1/4–4/4)*, `started_at`, `last_activity_at`, `expires_at`, `ended_at`.
3. **`admin_tickets`** — `id`, `ticket_code` (UNIQUE, `TKT-xxx` atau `ORD-xxx`), `customer_id`, `originating_session_id`, `status` (`waiting_admin`|`in_progress`|`closed`), `assigned_admin_phone`, `summary`, timestamps. *(Satu pelanggan maks. 1 tiket aktif — otomatis mem-pause bot.)*
4. **`messages`** — `id`, `customer_id`, `session_id`, `ticket_id`, `provider_message_id`, `direction`, `sender_type`, `sender_phone`, `recipient_phone`, `message_type`, `content`, `status`, timestamps.
5. **`processed_messages`** — deduplikasi event webhook berdasarkan `provider_event_id` & `event_fingerprint`.

---

## 4. Tabel Baru Khusus PD. Daging Sapi HE Bungsu

### 4.1 `products` (Katalog Daging & Stok Harian)

```sql
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,            -- contoh: PAHA, HAS_DALAM, SENGKEL
    name TEXT NOT NULL,                   -- contoh: Daging Paha / Rendang
    category TEXT NOT NULL DEFAULT 'daging', -- daging | tulang | giling | jeroan
    price_per_kg INTEGER NOT NULL,        -- Rupiah, contoh: 130000
    min_order_kg REAL NOT NULL DEFAULT 0.5,
    stock_status TEXT NOT NULL DEFAULT 'available',
    cooking_notes TEXT,                   -- contoh: Rendang, semur, dendeng
    b2b_note TEXT,                        -- catatan grosir opsional
    is_active INTEGER NOT NULL DEFAULT 1, -- 1 = tampil di katalog
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by TEXT,                      -- nomor WA admin terakhir yang update

    CHECK (price_per_kg >= 0),
    CHECK (min_order_kg > 0),
    CHECK (stock_status IN ('available', 'low', 'out_of_stock')),
    CHECK (is_active IN (0, 1))
);
```

Mapping status Bahasa Indonesia untuk Admin & tampilan pelanggan:
- `TERSEDIA` ↔ `available` → 🟢 Tersedia
- `MENIPIS` ↔ `low` → 🟡 Menipis
- `HABIS` ↔ `out_of_stock` → 🔴 Habis

### 4.2 `orders` (Pencatatan Order Draft Eceran / PO / Usaha)

```sql
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_code TEXT NOT NULL UNIQUE,      -- format: ORD-XXXXXX
    customer_id INTEGER NOT NULL,
    session_id INTEGER,
    ticket_id INTEGER,                    -- terhubung ke admin_tickets

    buyer_type TEXT NOT NULL DEFAULT 'retail', -- retail | b2b
    items_text TEXT NOT NULL,             -- teks asli pesanan / ringkasan item
    items_json TEXT,                      -- opsional hasil parsing untuk hitung estimasi
    cut_notes TEXT,                       -- request potong/giling
    fulfillment_method TEXT NOT NULL,     -- lapak | warehouse | delivery
    delivery_address TEXT,                -- diisi jika delivery
    schedule_type TEXT NOT NULL,          -- today | tomorrow
    schedule_note TEXT,                   -- perkiraan jam, contoh: "pagi sekitar 07:00"
    estimated_total INTEGER,              -- Rupiah (estimasi awal, boleh NULL jika bebas/B2B)
    status TEXT NOT NULL DEFAULT 'waiting_confirmation',

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at DATETIME,

    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE SET NULL,
    FOREIGN KEY (ticket_id) REFERENCES admin_tickets(id) ON DELETE SET NULL,

    CHECK (buyer_type IN ('retail', 'b2b')),
    CHECK (fulfillment_method IN ('lapak', 'warehouse', 'delivery')),
    CHECK (schedule_type IN ('today', 'tomorrow')),
    CHECK (status IN ('waiting_confirmation', 'confirmed', 'completed', 'cancelled'))
);

CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
```

### 4.3 `promos` (Info Promo Aktif Sederhana)

```sql
CREATE TABLE IF NOT EXISTS promos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content TEXT NOT NULL,                -- teks promo yang ditampilkan ke pelanggan
    is_active INTEGER NOT NULL DEFAULT 1, -- hanya 1 baris aktif pada Tahap 1
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by TEXT,

    CHECK (is_active IN (0, 1))
);
```

Logika sederhana:
- `PROMO <isi>` → nonaktifkan baris promo lama (`is_active = 0`), simpan baris baru (`is_active = 1`).
- `PROMO HAPUS` → set seluruh baris `is_active = 0`.
- Saat pelanggan cek Menu `6` / `PROMO`, ambil 1 baris dengan `is_active = 1` terbaru; jika tidak ada, kirim balasan sopan *"Saat ini belum ada promo khusus hari ini..."*.

---

## 5. Seed Data Contoh (`products`)

> **Seluruh harga di bawah adalah DATA CONTOH.**

| `code` | `name` | `category` | `price_per_kg` | `min_order_kg` | `stock_status` | `cooking_notes` |
|---|---|---|---|---|---|---|
| `HAS_DALAM` | Has Dalam (Tenderloin) | daging | 150000 | 0.5 | `available` | Steak, tumis, empal |
| `HAS_LUAR` | Has Luar (Sirloin) | daging | 140000 | 0.5 | `available` | Steak, tumis, yakiniku |
| `PAHA` | Daging Paha / Rendang | daging | 130000 | 0.5 | `available` | Rendang, semur, dendeng |
| `SENGKEL` | Sengkel (Shank) | daging | 130000 | 0.5 | `low` | Soto, rawon, bakso |
| `SANDUNG` | Sandung Lamur (Brisket) | daging | 115000 | 0.5 | `available` | Soto betawi, rawon, sop |
| `TETELAN` | Tetelan Sapi | daging | 75000 | 0.5 | `out_of_stock` | Kuah sop, bakso, soto |
| `TULANG` | Tulang Sop / Iga | tulang | 95000 | 1.0 | `available` | Sop iga, konro, kaldu |
| `GILING` | Daging Giling | giling | 135000 | 0.5 | `available` | Bakso, burger, perkedel |
| `HATI` | Hati Sapi | jeroan | 85000 | 0.5 | `available` | Sambal goreng, rendang |

---

## 6. Kebijakan Retensi & Backup

- **Pembersihan otomatis (`retention.py`):** riwayat `messages` dan `sessions` lama dibersihkan setelah 30 hari; **`products`, `orders`, dan `promos` tidak ikut dihapus otomatis** agar data katalog & rekap pesanan tetap aman.
- **Database template lama:** file `data/chatbot.db` dan `data/backups/` milik template travel **direset** saat mulai implementasi HE Bungsu.
- **Backup harian:** jalankan `python scripts/backup_database.py` (cron) dan salin berkala ke penyimpanan di luar server.
