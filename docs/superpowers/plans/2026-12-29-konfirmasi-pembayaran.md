# Konfirmasi Harga Pasti, Tagihan Transfer/COD & Notifikasi Order Implementation Plan

> **For agentic workers:** Native execution in this session (TDD, no git commits because workspace is not a git repo). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable admin to set exact meat price & delivery fee via `- / +` steppers (no typing) before confirming orders from UI or WhatsApp, auto-send itemized payment instructions + bank account details from `knowledge/company.json`, mark `Sudah Bayar` / `COD` directly as `completed` using `final_total` in Sales, and notify admin in both WhatsApp and `/admin` UI (10s polling + optional beep/browser notification).

**Architecture:** Idempotent SQLite column migration adds `final_subtotal`, `shipping_fee`, `final_total`, `payment_status`, `confirmed_at`, and `paid_at` to `orders`. `OrderService` gains `confirm_order_pricing`, `mark_order_paid_or_cod`, and `format_payment_bill`. `AdminService` adds `KONFIRMASI`, `LUNAS` (`SUDAH BAYAR`), and `COD` commands while reusing the same bill formatter. `admin_ui.py` exposes confirm/pay/alerts endpoints wired to `whatsapp_provider` and `admin_dashboard.html` implements the `- / +` confirm modal, `Sudah Bayar` / `COD` buttons, and 10s alert polling.

**Tech Stack:** Python 3.11, FastAPI, SQLite, Pydantic, vanilla HTML/CSS/JS (zero CDN), pytest.

**Spec:** [2026-12-29-konfirmasi-pembayaran-design.md](../specs/2026-12-29-konfirmasi-pembayaran-design.md)

## Global Constraints
- Target operational cost: **Rp0/bulan** (zero CDN, zero external push services).
- Do NOT wipe or break existing rows in `data/chatbot.db` (migration must be idempotent `ALTER TABLE`).
- Bank/QRIS/COD details come solely from `knowledge/company.json` (`payment_methods`).
- Retail orders (`O-x`) remain non-pausing (no `T-x` ticket created).
- Opsi B: clicking `Sudah Bayar` or `COD` marks order `completed` immediately and feeds `Sales` using `COALESCE(final_total, estimated_total)`.
- Opsi 2: `Ongkir` stepper only shows for `fulfillment_method == 'delivery'`; `Harga Daging` and `Ongkir` cannot be negative, and confirming with `final_subtotal <= 0` is blocked.
- Do NOT modify `app/.env`. Do NOT run `git init`/`git commit`.

## Review Focus
1. **Existing DB missing new columns:** `migrate_orders_payment_columns()` must be safe to run multiple times without error and keep existing order rows readable.
2. **Negative or zero prices:** `confirm_order_pricing` must reject `final_subtotal <= 0` or `shipping_fee < 0`, and non-delivery orders force `shipping_fee = 0`.
3. **Unconfigured/failing WhatsApp send from UI:** Confirming or marking paid/COD in `/admin` still commits DB state and returns `wa_sent: False` + `wa_notice` so the UI warns admin instead of failing silently.
4. **Sales aggregation with mixed legacy & confirmed orders:** `_compute_sales_summary` must use `final_total` when present and fall back to `estimated_total` for legacy orders, while reporting `paid`/`cod`/`unpaid` cleanly.
5. **UI polling noise on first load:** Initial load seeds `lastSeenOrderId` without firing a false "Order Baru!" alert; alerts only trigger when `latest_order_id > lastSeenOrderId`.

---

### Task 1: Schema & Idempotent DB Migration + Order Pricing/Payment Methods

**Files:**
- Modify: `app/database/schema.sql`
- Modify: `app/database/connection.py`
- Modify: `app/main.py`
- Modify: `app/services/order_service.py`
- Test: `tests/test_order_payment_flow.py`

**Interfaces:**
- Produces:
  - `migrate_orders_payment_columns() -> list[str]` in `app/database/connection.py` (adds missing columns from `final_subtotal`, `shipping_fee`, `final_total`, `payment_status`, `confirmed_at`, `paid_at`).
  - `OrderService.confirm_order_pricing(order_code: str, final_subtotal: int, shipping_fee: int = 0) -> dict[str, Any] | None`
  - `OrderService.mark_order_payment(order_code: str, payment_status: str) -> dict[str, Any] | None` (`'paid'` or `'cod'`; sets `status='completed'`, `paid_at`, `closed_at`).
  - `OrderService.format_payment_bill(order: dict[str, Any], company_info: dict[str, Any]) -> str`
  - Updated `OrderService.format_admin_order_notification(...)` with `KONFIRMASI <CODE> <HARGA> [ONGKIR]` hint.

- [ ] **Step 1: Write failing tests** for migration idempotency, `confirm_order_pricing` (valid, delivery vs lapak forced 0, rejects `<=0` / `<0`), `mark_order_payment` (`paid` & `cod` -> `completed`), and `format_payment_bill` containing bank account + total + delivery fee line only when `shipping_fee > 0`.
- [ ] **Step 2: Run pytest** to verify failure (`AttributeError` / missing functions).
- [ ] **Step 3: Implement** schema columns, `migrate_orders_payment_columns()` called in `initialize_database()` & `main.py` startup, and the 3 `OrderService` methods + notif hint update.
- [ ] **Step 4: Run pytest** (`tests/test_order_payment_flow.py` & `tests/test_product_promo_order.py`) and verify PASS.

### Task 2: WA Admin Commands (`KONFIRMASI`, `LUNAS`/`SUDAH BAYAR`, `COD`)

**Files:**
- Modify: `app/services/admin_service.py`
- Modify: `knowledge/bot_config.json` (update `admin.help_text`)
- Test: `tests/test_admin_service.py`

**Interfaces:**
- Consumes: `OrderService.confirm_order_pricing`, `OrderService.mark_order_payment`, `OrderService.format_payment_bill`, `KnowledgeService.get_company_info`.
- Produces:
  - `parse_admin_command` handles:
    - `KONFIRMASI <KODE> <HARGA_DAGING> [ONGKIR]`
    - `LUNAS <KODE>` / `SUDAH BAYAR <KODE>`
    - `COD <KODE>`
  - `handle_admin_command` executes those 3 commands, sends payment bill / thanks message to customer (best effort via `_send_if_configured`), closes linked ticket if any on `LUNAS`/`COD`, and logs outbound message.
  - `CEK <KODE>` displays `final_subtotal`, `shipping_fee`, `final_total`, and `payment_status` when present.

- [ ] **Step 1: Write failing tests** for parsing `KONFIRMASI O-1 195000`, `KONFIRMASI O-1 195000 15000`, `LUNAS O-1`, `SUDAH BAYAR O-1`, `COD O-1` + sync validation helpers.
- [ ] **Step 2: Run pytest** to verify failure.
- [ ] **Step 3: Implement** parser regexes, command handlers, updated `CEK` & `get_admin_help_text`, and `knowledge/bot_config.json`.
- [ ] **Step 4: Run pytest** (`tests/test_admin_service.py`) and verify PASS.

### Task 3: Admin UI API (`confirm`, `payment`, `alerts`, `sales` with `final_total`)

**Files:**
- Modify: `app/api/admin_ui.py`
- Test: `tests/test_admin_ui.py`

**Interfaces:**
- Consumes: `dependencies.order_service`, `dependencies.knowledge_service`, `dependencies.whatsapp_provider`, `dependencies.message_service`.
- Produces:
  - `POST /admin/api/orders/{order_code}/confirm` (`{final_subtotal: int, shipping_fee: int = 0}`) -> `{success, order, bill_message, wa_sent, wa_notice}`
  - `POST /admin/api/orders/{order_code}/payment` (`{payment_status: "paid" | "cod"}`) -> `{success, order, wa_sent, wa_notice}`
  - `GET /admin/api/alerts` -> `{latest_order_id, waiting_orders, active_orders, active_tickets, latest_order}`
  - `_compute_sales_summary` uses `COALESCE(final_total, estimated_total)` (`final_total` when not `None`, else `estimated_total`) and tracks `finalized_count` vs `estimated_only_count`.

- [ ] **Step 1: Write failing tests** for `_compute_sales_summary` preferring `final_total` over `estimated_total` and `_build_alerts_payload()` shape.
- [ ] **Step 2: Run pytest** to verify failure.
- [ ] **Step 3: Implement** `_build_alerts_payload()`, `_compute_sales_summary` update, and the 3 new endpoints in `app/api/admin_ui.py` (calling `migrate_orders_payment_columns()` safely on module load/startup too).
- [ ] **Step 4: Run pytest** (`tests/test_admin_ui.py`) and verify PASS.

### Task 4: Admin Dashboard UI (Stepper Modal, `Sudah Bayar`/`COD`, Live Alert Polling)

**Files:**
- Modify: `app/templates/admin_dashboard.html`

**Interfaces:**
- Consumes: `/admin/api/orders/{code}/confirm`, `/admin/api/orders/{code}/payment`, `/admin/api/alerts`, `order.final_subtotal`, `order.shipping_fee`, `order.final_total`, `order.payment_status`.

- [ ] **Step 1: Implement**
  - **Confirm Modal (Opsi 2 — zero typing):**
    - Read-only large currency displays (no `<input type="number">`).
    - `Harga Daging`: `[-10rb] [-5rb] [-1rb] Rp... [+1rb] [+5rb] [+10rb]`, plus `[+50rb] [+100rb]` row so promo/B2B orders starting at `Rp0` are quick to dial in.
    - `Ongkir` *(shown only when `fulfillment_method === 'delivery'`)*: `[-5rb] [-1rb] Rp... [+1rb] [+5rb]`.
    - Live `Total Tagihan` summary + `Konfirmasi & Kirim Tagihan` (disabled if `final_subtotal <= 0`).
  - **Order Card Actions (Opsi B):**
    - When `waiting_confirmation`: `Konfirmasi & Harga` | `Batal`.
    - When `confirmed`: `✓ Sudah Bayar` | `💵 COD` | `Batal`.
    - Show `Harga Pasti` (`+ Ongkir`) and payment badge (`Belum Bayar` / `Lunas` / `COD`) on both Order cards and Sales History.
  - **Live Alert Polling (Pendekatan 1):**
    - `setInterval` every 10s calling `/admin/api/alerts` while logged in.
    - Seed `lastSeenOrderId` silently on first overview load.
    - On `latest_order_id > lastSeenOrderId`: show prominent alert banner, optional gentle Web Audio beep, optional browser `Notification`, and auto-refresh overview.
    - Topbar toggle button (`🔔` / `🔕`) to enable/mute sound & request browser notification permission on user click.
- [ ] **Step 2: Verify JS syntax** with `node --check` and full Python AST + sync `pytest` suite.
- [ ] **Step 3: Update `README.md`** concise note on new `KONFIRMASI` / `LUNAS` / `COD` commands & UI flow.
