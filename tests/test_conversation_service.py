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
    assert "QRIS" not in pay["response"]
    assert "10:00 WIB" in pay["response"]

    cod_choice = service.process_message("saya bayar cod yaa")
    assert cod_choice["intent"] == "PAYMENT_COD_CHOICE"
    assert "terima kasih" in cod_choice["response"].lower()
    assert "CARA PESAN" not in cod_choice["response"]

    promo_svc = PromoService()
    old = promo_svc.list_active_promos()
    try:
        promo_svc.clear_promo()
        empty = service.process_message("6")
        assert empty["intent"] == "PROMO"
        assert empty["flow_state"] is None
        assert "belum ada promo" in empty["response"].lower() or "belum tersedia" in empty["response"].lower()

        promo_svc.set_promo("Paket Rendang Weekend 2 kg Rp250.000")
        active = service.process_message("6")
        assert active["flow_state"] == "order_promo_pick"
        assert "Paket Rendang Weekend 2 kg Rp250.000" in active["response"]
        assert "Ketik *2* ya!" not in active["response"]
    finally:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM promos WHERE content = 'Paket Rendang Weekend 2 kg Rp250.000'")
            for row in old:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (row["id"],))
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
        assert "catatan lainnya" in r2["response"].lower()

        r3 = service.process_message("Paha potong rendang, giling halus", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r3["flow_state"] == "order_fulfillment"

        r4 = service.process_message("3, kirim ke Jl. Melati No. 12", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r4["flow_state"] == "order_schedule"

        r5 = service.process_message("Besok pagi sekitar jam 7", customer_id=customer["id"], customer_phone=phone, display_name="Budi", session_id=session["id"], now_dt=morning)
        assert r5["flow_state"] == "order_confirm"
        assert "Rp197.500" in r5["response"]
        assert "Jl. Melati No. 12" in r5["response"]
        assert "Promo aktif:" not in r5["response"]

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
    old = promo_svc.list_active_promos()
    phone = f"62833{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Promo Buyer")
    try:
        promo_svc.set_promo("Paket Has Dalam Weekend 2 kg Rp270.000")
        session = repository.create_session(customer["id"])

        r1 = service.process_message("2", customer_id=customer["id"], session_id=session["id"])
        assert "Promo aktif: Paket Has Dalam Weekend 2 kg Rp270.000" in r1["response"]
        assert "Ambil promo" in r1["response"]

        # Ambil promo mencatat promo dulu & menanyakan tambahan (masih di langkah 1/4)
        r2 = service.process_message("Ambil promo", customer_id=customer["id"], session_id=session["id"])
        assert r2["flow_state"] == "order_promo_addons"
        assert "sudah dicatat" in r2["response"].lower()
        assert "tambahan" in r2["response"].lower()
        assert r2["context"]["order_draft"]["items_text"] == "Promo: Paket Has Dalam Weekend 2 kg Rp270.000"

        # Bisa tambah item lain selain promo
        r3 = service.process_message("Sengkel 1 kg", customer_id=customer["id"], session_id=session["id"])
        assert r3["flow_state"] == "order_cut"
        assert r3["context"]["order_draft"]["items_text"] == "Promo: Paket Has Dalam Weekend 2 kg Rp270.000 + Sengkel 1 kg"
        assert r3["context"]["order_draft"]["estimated_total"] is None

        # Atau jika promo saja (ketik "tidak" / "cukup")
        service.process_message("BATAL", customer_id=customer["id"], session_id=session["id"])
        service.process_message("2", customer_id=customer["id"], session_id=session["id"])
        service.process_message("Ambil promo", customer_id=customer["id"], session_id=session["id"])
        r_only = service.process_message("tidak", customer_id=customer["id"], session_id=session["id"])
        assert r_only["flow_state"] == "order_cut"
        assert r_only["context"]["order_draft"]["items_text"] == "Promo: Paket Has Dalam Weekend 2 kg Rp270.000"

        # Test multi-promo: pilih promo 2, lalu KEMBALI (tidak jadi ambil promo)
        promo_svc.add_promo("Paket Sop Iga Hemat Rp180.000")
        service.process_message("BATAL", customer_id=customer["id"], session_id=session["id"])
        menu6 = service.process_message("6", customer_id=customer["id"], session_id=session["id"])
        assert menu6["flow_state"] == "order_promo_pick"
        assert "1. Paket Has Dalam Weekend 2 kg Rp270.000" in menu6["response"]
        assert "2. Paket Sop Iga Hemat Rp180.000" in menu6["response"]
        assert "Ketik *2* ya!" not in menu6["response"]

        # Dari Menu 6 langsung ketik "1" -> pilih promo #1 -> tanya mau promo lain (order_promo_more)!
        pick_one = service.process_message("1", customer_id=customer["id"], session_id=session["id"])
        assert pick_one["intent"] == "ORDER"
        assert pick_one["flow_state"] == "order_promo_more"
        assert "mau ambil promo lainnya" in pick_one["response"].lower()
        assert pick_one["context"]["order_draft"]["items_text"] == "Promo: Paket Has Dalam Weekend 2 kg Rp270.000"

        # Bisa ambil promo ke-2 juga -> setelah semua promo diambil, lanjut tanya tambahan daging
        pick_second = service.process_message("1", customer_id=customer["id"], session_id=session["id"])
        assert pick_second["flow_state"] == "order_promo_addons"
        assert "Paket Has Dalam Weekend 2 kg Rp270.000" in pick_second["context"]["order_draft"]["items_text"]
        assert "Paket Sop Iga Hemat Rp180.000" in pick_second["context"]["order_draft"]["items_text"]

        # Dari Menu 6, jika ketik pertanyaan bebas/kata lain (mis. "alamat"), keluar mulus!
        service.process_message("BATAL", customer_id=customer["id"], session_id=session["id"])
        service.process_message("6", customer_id=customer["id"], session_id=session["id"])
        escaped = service.process_message("alamat", customer_id=customer["id"], session_id=session["id"])
        assert escaped["intent"] == "LOCATION"
        assert escaped["flow_state"] is None

        # Dari Menu 6, ketik KEMBALI -> kembali ke menu utama
        service.process_message("6", customer_id=customer["id"], session_id=session["id"])
        back_menu = service.process_message("KEMBALI", customer_id=customer["id"], session_id=session["id"])
        assert back_menu["intent"] == "MENU"
        assert back_menu["flow_state"] is None

        # Dari menu 2 -> Ambil promo -> pilih 2 -> CUKUP (tidak tambah promo lagi) -> tanya tambahan daging -> KEMBALI
        service.process_message("2", customer_id=customer["id"], session_id=session["id"])
        pick = service.process_message("Ambil promo", customer_id=customer["id"], session_id=session["id"])
        assert pick["flow_state"] == "order_promo_pick"
        chosen2 = service.process_message("2", customer_id=customer["id"], session_id=session["id"])
        assert chosen2["flow_state"] == "order_promo_more"
        no_more = service.process_message("CUKUP", customer_id=customer["id"], session_id=session["id"])
        assert no_more["flow_state"] == "order_promo_addons"
        back = service.process_message("KEMBALI", customer_id=customer["id"], session_id=session["id"])
        assert back["flow_state"] == "order_items"
        assert "tidak jadi ambil promo" in back["response"].lower()
        assert "items_text" not in back["context"]["order_draft"]

        # Shortcut langsung "Ambil promo 1" -> masuk tanya promo lain (order_promo_more)
        direct = service.process_message("Ambil promo 1", customer_id=customer["id"], session_id=session["id"])
        assert direct["flow_state"] == "order_promo_more"
        assert direct["context"]["order_draft"]["items_text"] == "Promo: Paket Has Dalam Weekend 2 kg Rp270.000"

        # Syarat serah terima promo (khusus ambil vs khusus ojol) & LEPAS PROMO
        promo_svc.clear_promo()
        p_pick = promo_svc.add_promo("Promo Ambil Toko 110rb", fulfillment_scope="pickup")
        p_ojol = promo_svc.add_promo("Promo Ojol Hemat 125rb", fulfillment_scope="delivery")
        service.process_message("BATAL", customer_id=customer["id"], session_id=session["id"])
        service.process_message("6", customer_id=customer["id"], session_id=session["id"])
        s1 = service.process_message("1", customer_id=customer["id"], session_id=session["id"])
        assert s1["flow_state"] == "order_promo_more"
        # Coba gabung promo ojol -> harus ditolak karena bentrok syarat serah terima!
        conflict = service.process_message("1", customer_id=customer["id"], session_id=session["id"])
        assert "berbeda" in conflict["response"].lower()
        assert conflict["flow_state"] == "order_promo_addons"
        assert conflict["context"]["order_draft"]["selected_promo_ids"] == [p_pick["id"]]

        # Langsung tambah Sengkel 1 kg -> potong utuh -> coba pilih 3 (Diantar) -> ditahan!
        service.process_message("Sengkel 1 kg", customer_id=customer["id"], session_id=session["id"])
        cut = service.process_message("utuh", customer_id=customer["id"], session_id=session["id"])
        assert "khusus ambil langsung" in cut["response"].lower()
        blocked = service.process_message("3, Jl. Merdeka No. 1", customer_id=customer["id"], session_id=session["id"])
        assert blocked["flow_state"] == "order_fulfillment"
        assert "lepas promo" in blocked["response"].lower()

        # LEPAS PROMO -> barang tambahan reguler (Sengkel 1 kg) tetap tersimpan!
        released = service.process_message("LEPAS PROMO", customer_id=customer["id"], session_id=session["id"])
        assert released["flow_state"] == "order_fulfillment"
        assert released["context"]["order_draft"]["items_text"] == "Sengkel 1 kg"
        assert released["context"]["order_draft"]["estimated_total"] == 130000
        assert p_ojol["fulfillment_scope"] == "delivery"
    finally:
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM promos WHERE content IN ('Paket Has Dalam Weekend 2 kg Rp270.000', 'Paket Sop Iga Hemat Rp180.000', 'Promo Ambil Toko 110rb', 'Promo Ojol Hemat 125rb')"
            )
            for row in old:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (row["id"],))
            conn.commit()
        finally:
            conn.close()
        repository.delete_customer(customer["id"])
