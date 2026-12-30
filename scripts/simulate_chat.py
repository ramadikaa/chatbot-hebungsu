"""Simulator chat lokal PD. Daging Sapi HE Bungsu (tanpa nomor WA & tanpa Docker).

Menyimulasikan alur WhatsApp asli secara penuh:
- Semua 8 menu pelanggan, order 4 langkah, promo, FAQ & AI Groq (bila API key diset)
- Semua 14 perintah admin (termasuk KONFIRMASI, LUNAS/SUDAH BAYAR, COD, BALAS, CEK, SELESAI)
- Menampilkan otomatis pesan tagihan/notif yang dikirim dari Web Admin UI (/admin)
- Perintah /bukti untuk simulasi kirim foto bukti transfer pelanggan

Cara pakai:
  python -m scripts.simulate_chat          # mode interaktif (real-time notif dari /admin)
  python -m scripts.simulate_chat --demo   # jalankan simulasi otomatis lengkap (mode sinkron)
"""

import asyncio
import sys
import threading
import time
import uuid

from app.core.config import settings
from app.database import repository
from app.database.connection import get_connection, initialize_database
from app.services.admin_service import AdminService
from app.services.conversation_service import ConversationService
from app.services.customer_service import CustomerService
from app.services.session_service import SessionService
from scripts.seed_products import seed_products


DEMO_STEPS = [
    ("customer", "Assalamualaikum, pagi pak"),
    ("customer", "1"),
    ("customer", "6"),
    ("customer", "daging yang enak buat rendang apa ya?"),
    ("customer", "2"),
    ("customer", "Daging paha 1 kg sama daging giling 0,5 kg"),
    ("customer", "Paha potong rendang, giling halus"),
    ("customer", "3, kirim ke Jl. Melati No. 12"),
    ("customer", "Besok pagi sekitar jam 7"),
    ("customer", "YA"),
    ("admin", "DAFTAR"),
    ("admin", "PROMO Paket Rendang Weekend 2 kg Rp250.000"),
    ("admin", "ORDER"),
]

_PRINT_LOCK = threading.Lock()


def _fetch_outbound_notifications(customer_id: int, after_id: int) -> list[dict]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, sender_type, message_type, status, content, created_at
            FROM messages
            WHERE customer_id = ?
              AND direction = 'outbound'
              AND sender_type IN ('admin', 'system')
              AND id > ?
            ORDER BY id ASC
            """,
            (customer_id, after_id),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _get_max_outbound_id(customer_id: int) -> int:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT COALESCE(MAX(id), 0) AS max_id
            FROM messages
            WHERE customer_id = ?
              AND direction = 'outbound'
              AND sender_type IN ('admin', 'system')
            """,
            (customer_id,),
        ).fetchone()
        return int(row["max_id"]) if row else 0
    finally:
        conn.close()


def _get_last_pending_start_id(customer_id: int) -> int:
    """Agar notif pending yang sudah dikirim dari /admin sebelum simulator dibuka tetap tampil."""
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT MIN(id) AS min_pending
            FROM messages
            WHERE customer_id = ?
              AND direction = 'outbound'
              AND sender_type IN ('admin', 'system')
              AND status = 'pending'
            """,
            (customer_id,),
        ).fetchone()
        if row and row["min_pending"] is not None:
            return int(row["min_pending"]) - 1
        return _get_max_outbound_id(customer_id)
    finally:
        conn.close()


def _print_notifications(
    rows: list[dict],
    *,
    prompt_after: str | None = None,
) -> None:
    if not rows:
        return
    with _PRINT_LOCK:
        print()
        for r in rows:
            label = "BALASAN ADMIN" if r["sender_type"] == "admin" else "NOTIF WA -> PELANGGAN"
            tag = " [simulasi lokal / pending]" if r["status"] == "pending" else ""
            print(f"[{label}{tag}]\n{r['content']}\n")
        if prompt_after is not None:
            sys.stdout.write(prompt_after)
            sys.stdout.flush()


def _simulate_receipt_media(
    customer: dict,
    admin: AdminService,
) -> None:
    active_ticket = admin.get_active_ticket(customer["id"])
    latest_order = admin.orders.get_latest_active_order(customer["id"])
    if active_ticket is not None:
        print(
            "\n[PELANGGAN] > [Mengirim foto bukti transfer]\n"
            f"[NOTIF WA ADMIN] Bukti transfer diteruskan ke admin untuk tiket {active_ticket['ticket_code']}.\n"
        )
        return
    if latest_order is not None:
        print(
            "\n[PELANGGAN] > [Mengirim foto bukti transfer]\n"
            f"[NOTIF WA ADMIN] Bukti transfer diteruskan ke admin untuk pesanan *{latest_order['order_code']}*.\n"
            f"[BOT]\nTerima kasih! Bukti/lampiran untuk pesanan *{latest_order['order_code']}* "
            "sudah kami teruskan ke admin. 🙏\n_Ketik *8* jika ingin bicara langsung dengan admin._\n"
        )
        return
    print(
        "\n[PELANGGAN] > [Mengirim foto bukti transfer]\n"
        "[BOT]\nSaat ini tidak ada pesanan aktif yang terbuka. Ketik *8* untuk bicara dengan admin "
        "atau *MENU* untuk lihat layanan. 🙏\n"
    )


def _run_turn(
    role: str,
    text: str,
    *,
    customer: dict,
    session: dict,
    conv: ConversationService,
    admin: AdminService,
    admin_phone: str,
    use_ai: bool = False,
    run_full_admin: bool = False,
    history: list[dict[str, str]] | None = None,
) -> None:
    if role == "admin":
        parsed = admin.parse_admin_command(text)
        res = admin._execute_catalog_or_promo_command(parsed, admin_phone)
        if res is not None:
            print(f"\n[ADMIN] > {text}\n[BOT]   {res['response']}\n")
            return
        if run_full_admin:
            full_res = asyncio.run(admin.handle_admin_command(admin_phone, text))
            print(f"\n[ADMIN] > {text}\n[BOT]   {full_res.get('response', '-')}\n")
            return
        print(
            f"\n[ADMIN] > {text}\n[BOT]   "
            f"[Perintah {parsed['command']} siap dijalankan di mode interaktif/WAHA]\n"
        )
        return

    active_ticket = admin.get_active_ticket(customer["id"])
    if active_ticket is not None:
        print(
            f"\n[PELANGGAN] > {text}\n"
            f"[SYSTEM]    Bot sedang pause (tiket aktif: {active_ticket['ticket_code']}). "
            "Pesan diteruskan ke WA Admin.\n"
        )
        return

    if use_ai:
        res = asyncio.run(
            conv.process_message_async(
                text,
                conversation_history=history or [],
                customer_id=customer["id"],
                customer_phone=customer["phone_number"],
                display_name=customer.get("display_name"),
                session_id=session["id"],
            )
        )
    else:
        res = conv.process_message(
            text,
            customer_id=customer["id"],
            customer_phone=customer["phone_number"],
            display_name=customer.get("display_name"),
            session_id=session["id"],
        )

    source_tag = f" ({res.get('source', 'rule')})"
    if res.get("error_code"):
        source_tag += f" [err: {res['error_code']}]"

    print(f"\n[PELANGGAN] > {text}\n[BOT]{source_tag}\n{res['response']}\n")
    if res.get("admin_notification"):
        print(f"[NOTIF WA ADMIN]\n{res['admin_notification']}\n")

    if history is not None:
        history.append({"role": "user", "content": text})
        history.append({"role": "assistant", "content": res["response"]})
        del history[:-12]


def run_demo() -> None:
    initialize_database()
    seed_products()
    phone = f"62899{uuid.uuid4().int % 10000000:07d}"
    admin_phone = "628111000999"
    customer = repository.create_customer(phone, "Budi (Demo)")
    session = repository.create_session(customer["id"])
    conv = ConversationService()
    admin = AdminService()
    orig_promos = admin.promos.list_active_promos(include_sold_out=True)

    try:
        print("=== DEMO ALUR CHAT PD. DAGING SAPI HE BUNGSU (DATA CONTOH) ===")
        for role, text in DEMO_STEPS:
            _run_turn(
                role,
                text,
                customer=customer,
                session=session,
                conv=conv,
                admin=admin,
                admin_phone=admin_phone,
                use_ai=False,
                run_full_admin=False,
            )
    finally:
        repository.delete_customer(customer["id"])
        conn = get_connection()
        try:
            conn.execute("DELETE FROM promos WHERE content = 'Paket Rendang Weekend 2 kg Rp250.000'")
            for row in orig_promos:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (row["id"],))
            conn.commit()
        finally:
            conn.close()


def run_interactive() -> None:
    initialize_database()
    seed_products()
    cs = CustomerService()
    ss = SessionService()
    conv = ConversationService()
    admin = AdminService()

    customer = cs.get_or_create_customer("6289900000001", "Tester Lokal")
    session = ss.get_or_create_session(customer["id"])
    admin_phone = (settings.admin_number_list or ["628111000999"])[0]
    role_state = {"role": "customer"}
    history: list[dict[str, str]] = []
    # Pastikan admin_phone yang dipakai simulator dianggap admin terdaftar oleh AdminService
    if admin_phone not in admin.get_admin_numbers():
        settings.admin_numbers = (
            f"{settings.admin_numbers},{admin_phone}" if settings.admin_numbers else admin_phone
        )

    last_msg_state = {"id": _get_last_pending_start_id(customer["id"])}
    stop_event = threading.Event()
    state_lock = threading.Lock()

    def _flush_notifications(prompt_after: str | None = None) -> None:
        with state_lock:
            rows = _fetch_outbound_notifications(customer["id"], last_msg_state["id"])
            if rows:
                last_msg_state["id"] = max(r["id"] for r in rows)
        if rows:
            _print_notifications(rows, prompt_after=prompt_after)

    def _watcher() -> None:
        while not stop_event.wait(1.5):
            try:
                _flush_notifications(prompt_after=f"[{role_state['role'].upper()}] > ")
            except Exception:
                continue

    ai_ready = bool(settings.ai_enabled and settings.groq_api_key)
    print("=== SIMULATOR CHAT ASLI — PD. DAGING SAPI HE BUNGSU ===")
    print(f"Status AI Groq: {'AKTIF (' + settings.groq_model + ')' if ai_ready else 'BELUM AKTIF (set GROQ_API_KEY di app/.env)'}")
    print("Perintah simulator: /admin, /user, /bukti, /ceknotif, /reset, /keluar")
    print("Notifikasi dari /admin (Konfirmasi/Tagihan, Lunas/COD, Balas) tampil otomatis.\n")

    # Tampilkan notif pending yang mungkin sudah dikirim dari /admin sebelum simulator dibuka
    _flush_notifications()

    watcher_thread = threading.Thread(target=_watcher, daemon=True)
    watcher_thread.start()

    try:
        while True:
            try:
                text = input(f"[{role_state['role'].upper()}] > ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nKeluar.")
                break

            _flush_notifications()
            if not text:
                continue
            low = text.lower()
            if low in ("/keluar", "/exit", "quit"):
                break
            if low == "/ceknotif":
                print("-> Tidak ada notifikasi baru lainnya.\n")
                continue
            if low == "/admin":
                role_state["role"] = "admin"
                print("-> Beralih ke mode ADMIN (14 perintah: DAFTAR, HARGA, STOK, UPDATE, PROMO, ORDER, KONFIRMASI, LUNAS, COD, BALAS, CEK, SELESAI, BANTUAN)")
                continue
            if low == "/user":
                role_state["role"] = "customer"
                print("-> Beralih ke mode PELANGGAN")
                continue
            if low == "/bukti":
                _simulate_receipt_media(customer, admin)
                continue
            if low == "/reset":
                repository.delete_customer(customer["id"])
                customer = cs.get_or_create_customer("6289900000001", "Tester Lokal")
                session = ss.get_or_create_session(customer["id"])
                history.clear()
                with state_lock:
                    last_msg_state["id"] = _get_max_outbound_id(customer["id"])
                print("-> Sesi, order & tiket tester direset.")
                continue

            with _PRINT_LOCK:
                _run_turn(
                    role_state["role"],
                    text,
                    customer=customer,
                    session=session,
                    conv=conv,
                    admin=admin,
                    admin_phone=admin_phone,
                    use_ai=ai_ready,
                    run_full_admin=True,
                    history=history,
                )
            _flush_notifications()
    finally:
        stop_event.set()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        run_demo()
    else:
        run_interactive()
