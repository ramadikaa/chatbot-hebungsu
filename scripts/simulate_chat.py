"""Simulator chat lokal PD. Daging Sapi HE Bungsu (tanpa nomor WA & tanpa Docker).

Cara pakai:
  python -m scripts.simulate_chat          # mode interaktif (mendukung AI Groq bila API key diset)
  python -m scripts.simulate_chat --demo   # jalankan simulasi otomatis lengkap (mode sinkron)
"""

import asyncio
import sys
import uuid

from app.core.config import settings
from app.database import repository
from app.database.connection import initialize_database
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
    history: list[dict[str, str]] | None = None,
) -> None:
    if role == "admin":
        parsed = admin.parse_admin_command(text)
        res = admin._execute_catalog_or_promo_command(parsed, admin_phone)
        reply = res["response"] if res else f"[Perintah {parsed['command']} siap dijalankan di mode async/WAHA]"
        print(f"\n[ADMIN] > {text}\n[BOT]   {reply}\n")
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
    orig_promo = admin.promos.get_active_promo()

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
            )
    finally:
        repository.delete_customer(customer["id"])
        admin.promos.clear_promo()
        if orig_promo:
            admin.promos.set_promo(orig_promo["content"], orig_promo.get("updated_by"))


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
    role = "customer"
    history: list[dict[str, str]] = []

    ai_ready = bool(settings.ai_enabled and settings.groq_api_key)
    print("=== SIMULATOR CHAT PD. DAGING SAPI HE BUNGSU ===")
    print(f"Status AI Groq: {'AKTIF (' + settings.groq_model + ')' if ai_ready else 'BELUM AKTIF (set GROQ_API_KEY di app/.env)'}")
    print("Perintah simulator: /admin, /user, /reset, /keluar\n")

    while True:
        try:
            text = input(f"[{role.upper()}] > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nKeluar.")
            break
        if not text:
            continue
        if text.lower() in ("/keluar", "/exit", "quit"):
            break
        if text.lower() == "/admin":
            role = "admin"
            print("-> Beralih ke mode ADMIN (DAFTAR, HARGA, STOK, UPDATE, PROMO, ORDER, BANTUAN)")
            continue
        if text.lower() == "/user":
            role = "customer"
            print("-> Beralih ke mode PELANGGAN")
            continue
        if text.lower() == "/reset":
            repository.delete_customer(customer["id"])
            customer = cs.get_or_create_customer("6289900000001", "Tester Lokal")
            session = ss.get_or_create_session(customer["id"])
            history.clear()
            print("-> Sesi & tiket tester direset.")
            continue

        _run_turn(
            role,
            text,
            customer=customer,
            session=session,
            conv=conv,
            admin=admin,
            admin_phone=admin_phone,
            use_ai=ai_ready,
            history=history,
        )


if __name__ == "__main__":
    if "--demo" in sys.argv:
        run_demo()
    else:
        run_interactive()
