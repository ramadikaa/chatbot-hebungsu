import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.database import repository
from app.database.connection import get_connection
from app.services.conversation_service import ConversationService
from app.services.promo_service import PromoService
from scripts.seed_products import seed_products


@pytest.fixture
def service():
    seed_products()
    return ConversationService()


def test_menu_renders_8_items_with_bungsu_identity(service):
    daytime = datetime(2026, 12, 29, 7, 0, tzinfo=ZoneInfo("Asia/Jakarta"))
    result = service.process_message("Assalamualaikum, pagi pak", display_name="Budi", now_dt=daytime)

    assert result["intent"] == "START"
    assert "PD. Daging Sapi HE Bungsu" in result["response"]
    assert "1. Lihat Katalog" in result["response"]
    assert "6. Promo Hari Ini" in result["response"]
    assert "8. Hubungi Admin" in result["response"]
    assert "Budi" in result["response"]
    assert "\n. " not in result["response"]


def test_outside_hours_notice_shown_at_night(service):
    night = datetime(2026, 12, 29, 21, 40, tzinfo=ZoneInfo("Asia/Jakarta"))
    result = service.process_message("halo", now_dt=night)

    low = result["response"].lower()
    assert "tutup" in low or "jam operasional hari ini sudah selesai" in low
    assert "PO Besok" in result["response"]


def test_catalog_location_payment_and_promo(service):
    cat = service.process_message("1")
    assert cat["intent"] == "CATALOG"
    assert "Rp130.000/kg" in cat["response"]

    loc = service.process_message("4")
    assert loc["intent"] == "LOCATION"
    assert "Lapak Pasar" in loc["response"]
    assert "Gudang" in loc["response"]

    pay = service.process_message("5")
    assert pay["intent"] == "PAYMENT"
    assert "Transfer Bank" in pay["response"]
    assert "10:00 WIB" in pay["response"]

    promo_svc = PromoService()
    old = promo_svc.get_active_promo()
    try:
        promo_svc.clear_promo()
        empty = service.process_message("6")
        assert empty["intent"] == "PROMO"
        assert "belum ada promo" in empty["response"].lower() or "belum tersedia" in empty["response"].lower()

        promo_svc.set_promo("Paket Rendang Weekend 2 kg Rp250.000")
        active = service.process_message("6")
        assert "Paket Rendang Weekend 2 kg Rp250.000" in active["response"]
    finally:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM promos WHERE content = 'Paket Rendang Weekend 2 kg Rp250.000'")
            if old:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (old["id"],))
            conn.commit()
        finally:
            conn.close()


def test_full_4_step_order_flow_and_confirmation(service):
    phone = f"62877{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Budi")
    try:
        session = repository.create_session(customer["id"])
        morning = datetime(2026, 12, 29, 6, 12, tzinfo=ZoneInfo("Asia/Jakarta"))

        r1 = service.process_message("2", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r1["flow_state"] == "order_items"

        r2 = service.process_message("Daging paha 1 kg sama daging giling 0,5 kg", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r2["flow_state"] == "order_cut"

        r3 = service.process_message("Paha potong rendang, giling halus", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r3["flow_state"] == "order_fulfillment"

        r4 = service.process_message("3, kirim ke Jl. Melati No. 12", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r4["flow_state"] == "order_schedule"

        r5 = service.process_message("Besok pagi sekitar jam 7", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r5["flow_state"] == "order_confirm"
        assert "Rp197.500" in r5["response"]
        assert "Jl. Melati No. 12" in r5["response"]

        r6 = service.process_message("YA", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r6["flow_state"] is None
        assert r6["handover"] is True
        assert r6["order"]["order_code"].startswith("O-")
        assert r6["ticket"] is None
        assert "ORDER BARU" in r6["admin_notification"]
    finally:
        repository.delete_customer(customer["id"])


def test_order_cancel_and_b2b_handover(service):
    phone = f"62866{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Warung Soto")
    try:
        session = repository.create_session(customer["id"])
        service.process_message("2", customer_id=customer["id"], session_id=session["id"])
        cancelled = service.process_message("BATAL", customer_id=customer["id"], session_id=session["id"])
        assert cancelled["flow_state"] is None
        assert cancelled["intent"] == "CANCEL"

        b2b_start = service.process_message("3", customer_id=customer["id"], session_id=session["id"])
        assert b2b_start["flow_state"] == "b2b_inquiry"

        b2b_done = service.process_message(
            "Warung soto butuh sengkel 15 kg tiap 2 hari",
            customer_id=customer["id"],
            customer_phone=phone,
            display_name="Warung Soto",
            session_id=session["id"],
        )
        assert b2b_done["handover"] is True
        assert b2b_done["order"]["buyer_type"] == "b2b"
        assert b2b_done["ticket"]["ticket_code"].startswith("T-")
    finally:
        repository.delete_customer(customer["id"])


def test_product_detail_and_cutoff_suggests_po(service):
    detail = service.process_message("ada tetelan?")
    assert detail["intent"] == "PRODUCT_DETAIL"
    assert "Tetelan Sapi" in detail["response"]
    assert any(label in detail["response"] for label in ("Tersedia", "Menipis", "Habis"))

    phone = f"62844{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Afternoon Buyer")
    try:
        session = repository.create_session(customer["id"])
        afternoon = datetime(2026, 12, 29, 13, 0, tzinfo=ZoneInfo("Asia/Jakarta"))
        service.process_message("2", customer_id=customer["id"], session_id=session["id"], now_dt=afternoon)
        service.process_message("Paha 1 kg", customer_id=customer["id"], session_id=session["id"], now_dt=afternoon)
        service.process_message("utuh", customer_id=customer["id"], session_id=session["id"], now_dt=afternoon)
        sched = service.process_message("1", customer_id=customer["id"], session_id=session["id"], now_dt=afternoon)
        assert sched["flow_state"] == "order_schedule"
        assert "PO Besok" in sched["response"]
    finally:
        repository.delete_customer(customer["id"])


def test_order_step_1_shows_promo_hint_and_accepts_ambil_promo(service):
    promo_svc = PromoService()
    old = promo_svc.get_active_promo()
    phone = f"62833{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Promo Buyer")
    try:
        promo_svc.set_promo("Paket Has Dalam Weekend 2 kg Rp270.000")
        session = repository.create_session(customer["id"])

        r1 = service.process_message("2", customer_id=customer["id"], session_id=session["id"])
        assert "Promo aktif: Paket Has Dalam Weekend 2 kg Rp270.000" in r1["response"]
        assert "Ambil promo" in r1["response"]

        r2 = service.process_message("Ambil promo", customer_id=customer["id"], session_id=session["id"])
        assert r2["flow_state"] == "order_cut"
        assert r2["context"]["order_draft"]["items_text"] == "Promo: Paket Has Dalam Weekend 2 kg Rp270.000"
        assert r2["context"]["order_draft"]["estimated_total"] is None
    finally:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM promos WHERE content = 'Paket Has Dalam Weekend 2 kg Rp270.000'")
            if old:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (old["id"],))
            conn.commit()
        finally:
            conn.close()
        repository.delete_customer(customer["id"])
