# Tahap 1 — Pembersihan Template & Konfigurasi Baru Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Menyiapkan fondasi backend untuk **PD. Daging Sapi HE Bungsu** dengan mengganti identitas/konfigurasi lama Travel Agent, memperbaiki bug key menu `"id"` vs `"number"`, memperbaiki typo `app/.env.example`, dan mereset database lama dengan aman tanpa merusak test suite yang ada.

**Architecture:** Perubahan minimal dan terarah pada konfigurasi (`app/core/config.py`), entrypoint (`app/main.py`), template environment (`app/.env.example`), formatter menu (`app/services/conversation_service.py`), dan reset database (`data/chatbot.db`). File JSON lama travel (`knowledge/*.json`) **sengaja dipertahankan dulu di Tahap 1** dan baru diganti pada Tahap 2 agar seluruh test yang sudah ada tetap hijau.

**Tech Stack:** Python 3.11, FastAPI, Pydantic Settings, SQLite, pytest.

**Spec:** [Implementation-Plan.md](../../Implementation-Plan.md) (Tahap 1), [System-Architecture.md](../../System-Architecture.md) (§3–§4, §6), [Conversation-Flow.md](../../Conversation-Flow.md) (§4 catatan bug menu).

## Global Constraints

- Proyek ini **bukan git repository** — jangan menjalankan `git init` atau `git commit` tanpa persetujuan user.
- Jangan menimpa `app/.env` asli milik user (hanya perbarui `app/.env.example`).
- Database lama template diarsipkan ke `data/archive_template/` (jangan langsung dihapus permanen).
- Seluruh nilai konfigurasi baru wajib sesuai spec: `whatsapp_provider` default `"waha"`, `ai_enabled` default `True`, `ai_max_tokens` default `350`, `ai_history_limit` default `6`, `order_cutoff_hour` default `10`, `timezone` default `"Asia/Jakarta"`.
- Seluruh test `pytest` eksisting harus tetap lulus setelah Tahap 1 selesai.

## Review Focus

- **`WHATSAPP_PROVIDER` tidak valid (mis. `"telegram"`):** Pydantic `Literal["waha", "fonnte"]` harus menolak saat `Settings` diinisialisasi dengan `ValidationError`.
- **`order_cutoff_hour` di luar jam 0–23 atau `ai_max_tokens` terlalu kecil (<50):** `Field` validation mencegah salah konfigurasi runtime.
- **Typo `KNOWLEDGE_BASE_PATH=knowledgev` pada `app/.env.example`:** harus diperbaiki menjadi `knowledge`.
- **Menu `"id"` vs `"number"` di `ConversationService._handle_menu`:** item menu di `knowledge/bot_config.json` memakai `"id"`, sementara test atau data lama mungkin memakai `"number"` — keduanya harus menghasilkan `"1. ..."` tanpa string kosong `". ..."`.
- **Reset `data/chatbot.db`:** arsipkan dulu `data/chatbot.db` dan isi `data/backups/` lama ke `data/archive_template/` lalu jalankan `scripts/init_database.py` sehingga `data/chatbot.db` baru bersih (0 baris data travel) dan seluruh tabel + foreign key aktif.

---

### Task 1: Update Konfigurasi & Identitas Aplikasi HE Bungsu

**Files:**
- Modify: `app/core/config.py:21-45`
- Modify: `app/main.py:8-23`
- Modify: `app/.env.example:1-16`
- Test: `tests/test_config.py`
- Test: `tests/test_health.py`

**Interfaces:**
- Consumes: `pydantic.Field`, `pydantic.SecretStr`, `typing.Literal`
- Produces: `Settings` fields:
  - `app_name: str = "PD. Daging Sapi HE Bungsu WhatsApp Chatbot"`
  - `whatsapp_provider: Literal["waha", "fonnte"] = "waha"`
  - `waha_base_url: str = "http://localhost:3000"`
  - `waha_session: str = "default"`
  - `waha_api_key: SecretStr | None = None`
  - `waha_webhook_hmac_key: SecretStr | None = None`
  - `ai_enabled: bool = True`
  - `ai_max_tokens: int = Field(default=350, ge=50, le=2000)`
  - `ai_history_limit: int = Field(default=6, ge=1, le=20)`
  - `order_cutoff_hour: int = Field(default=10, ge=0, le=23)`
  - `timezone: str = "Asia/Jakarta"`

- [ ] **Step 1: Write failing tests in `tests/test_config.py` and `tests/test_health.py`**

Tambahkan di `tests/test_config.py`:
```python
import pytest
from pydantic import ValidationError


def test_he_bungsu_defaults():
    config = Settings(_env_file=None)

    assert config.app_name == "PD. Daging Sapi HE Bungsu WhatsApp Chatbot"
    assert config.whatsapp_provider == "waha"
    assert config.waha_base_url == "http://localhost:3000"
    assert config.waha_session == "default"
    assert config.ai_enabled is True
    assert config.ai_max_tokens == 350
    assert config.ai_history_limit == 6
    assert config.order_cutoff_hour == 10
    assert config.timezone == "Asia/Jakarta"


def test_invalid_whatsapp_provider_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, whatsapp_provider="telegram")


def test_invalid_cutoff_hour_and_ai_limits_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, order_cutoff_hour=24)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_max_tokens=10)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_history_limit=0)
```

Perbarui `test_root_endpoint` di `tests/test_health.py`:
```python
def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "running"
    assert "HE Bungsu" in response.json()["message"]
    assert app.title == "WhatsApp Chatbot - PD. Daging Sapi HE Bungsu"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_config.py tests/test_health.py -v`
Expected: FAIL pada assertion `app_name`, field `whatsapp_provider` belum ada, dan `message` / `title` masih `"Travel Agent"`.

- [ ] **Step 3: Update `app/core/config.py`, `app/main.py`, dan `app/.env.example`**

- Di `app/core/config.py`:
  - Import `Literal` dari `typing` dan `Field` dari `pydantic`.
  - Ubah default `app_name` ke `"PD. Daging Sapi HE Bungsu WhatsApp Chatbot"`.
  - Tambahkan field `ai_enabled`, `ai_max_tokens`, `ai_history_limit`, `whatsapp_provider`, `waha_base_url`, `waha_session`, `waha_api_key`, `waha_webhook_hmac_key`, `order_cutoff_hour`, dan `timezone` sesuai blok **Interfaces**. Pertahankan `fonnte_api_token` dan `fonnte_webhook_secret` sebagai provider cadangan.
- Di `app/main.py`:
  - `title="WhatsApp Chatbot - PD. Daging Sapi HE Bungsu"`
  - `description="Backend chatbot WhatsApp PD. Daging Sapi HE Bungsu."`
  - `version="2.0.0"`
  - `root()` mengembalikan `{"message": "PD. Daging Sapi HE Bungsu WhatsApp Chatbot API", "status": "running"}`.
- Di `app/.env.example`:
  - Perbarui `APP_NAME=PD. Daging Sapi HE Bungsu WhatsApp Chatbot`.
  - Perbaiki typo `KNOWLEDGE_BASE_PATH=knowledgev` menjadi `KNOWLEDGE_BASE_PATH=knowledge`.
  - Tambahkan placeholder untuk `WHATSAPP_PROVIDER=waha`, `WAHA_BASE_URL=http://localhost:3000`, `WAHA_SESSION=default`, `WAHA_API_KEY=`, `WAHA_WEBHOOK_HMAC_KEY=`, `AI_ENABLED=true`, `AI_MAX_TOKENS=350`, `AI_HISTORY_LIMIT=6`, `ORDER_CUTOFF_HOUR=10`, `TIMEZONE=Asia/Jakarta` (biarkan `FONNTE_*` sebagai cadangan).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_config.py tests/test_health.py -v`
Expected: PASS seluruh test.

---

### Task 2: Perbaiki Bug Key Menu `"id"` vs `"number"` di `ConversationService`

**Files:**
- Modify: `app/services/conversation_service.py:139-145`
- Test: `tests/test_conversation_service.py`

**Interfaces:**
- Consumes: `knowledge_service.get_bot_config()` (`main_menu` list of dicts with `"id"` or `"number"`)
- Produces: `_handle_menu` menampilkan baris bernomor rapi (`"1. <label>"` dst.) tanpa nomor kosong.

- [ ] **Step 1: Write failing test in `tests/test_conversation_service.py`**

```python
def test_menu_renders_item_numbers_from_id_key(service):
    result = service.process_message("menu")

    assert "1. " in result["response"]
    assert "7. " in result["response"]
    assert "\n. " not in result["response"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_conversation_service.py::test_menu_renders_item_numbers_from_id_key -v`
Expected: FAIL karena `item.get("number", "")` menghasilkan `". Informasi Paket Wisata"`.

- [ ] **Step 3: Update `_handle_menu` di `app/services/conversation_service.py`**

Ganti `number = item.get("number", "")` menjadi `number = item.get("id") or item.get("number", "")`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_conversation_service.py::test_menu_renders_item_numbers_from_id_key -v`
Expected: PASS.

---

### Task 3: Arsipkan & Reset Database Lama Template

**Files:**
- Move: `data/chatbot.db` → `data/archive_template/chatbot.db`
- Move: `data/backups/*` → `data/archive_template/backups/`
- Regenerate: `data/chatbot.db` (via `scripts/init_database.py`)

- [ ] **Step 1: Arsipkan database & backup lama**

Jalankan PowerShell:
```powershell
New-Item -ItemType Directory -Force -Path "data\archive_template\backups"
Move-Item -Force -Path "data\chatbot.db" -Destination "data\archive_template\chatbot.db"
Get-ChildItem -Path "data\backups" -File | Move-Item -Force -Destination "data\archive_template\backups\"
```

- [ ] **Step 2: Inisialisasi ulang `data/chatbot.db` kosong**

Run: `python -m scripts.init_database`
Expected: `"Database berhasil diinisialisasi."`

- [ ] **Step 3: Verifikasi struktur tabel, foreign key, dan database bersih**

Run: `python -m scripts.check_database`
Expected: menampilkan 5 tabel (`customers`, `sessions`, `admin_tickets`, `messages`, `processed_messages`) dan `FOREIGN KEY: 1`.

Run: `python -c "import sqlite3; c=sqlite3.connect('data/chatbot.db'); print({t: c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ['customers','sessions','admin_tickets','messages','processed_messages']})"`
Expected: seluruh count bernilai `0`.

- [ ] **Step 4: Jalankan seluruh test suite untuk verifikasi akhir Tahap 1**

Run: `pytest -v`
Expected: PASS 100% tanpa regresi.

---

## Catatan Pasca-Tahap 1

- Beritahu user key baru opsional di `app/.env` jika user ingin menyalinnya dari `app/.env.example`.
- Tahap berikutnya (**Tahap 2**): tambah tabel `products`, `orders`, `promos` di `app/database/schema.sql`, buat `scripts/seed_products.py`, ganti `knowledge/*.json` ke domain **PD. Daging Sapi HE Bungsu**, dan update `retention.py`.
