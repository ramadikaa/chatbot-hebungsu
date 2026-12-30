import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from app.api.admin_ui import build_overview_payload, generate_orders_csv
from app.database import repository
from app.database.connection import migrate_store_status_table
from app.services.conversation_service import ConversationService
from app.services.store_status_service import StoreStatusService, format_reopen_date_id
from scripts.seed_products import seed_products


def test_store_status_migration_and_chat_behavior():
    migrate_store_status_table()
    svc = StoreStatusService()
    original = svc.get_status()
    seed_products()
    conv = ConversationService(store_status_service=svc)
    phone = f"62821{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Libur Tester")
    session = repository.create_session(customer["id"])

    try:
        assert format_reopen_date_id("2027-01-03") == "Minggu, 3 Jan 2027"

        # 1. Tutup sementara + tetap terima PO
        closed_po = svc.set_status(
            is_closed=True,
            reason="Libur Tahun Baru",
            reopen_date="2027-01-03",
            allow_po=True,
            updated_by="admin-ui",
        )
        assert closed_po["is_closed"] is True
        assert closed_po["reopen_date_label"] == "Minggu, 3 Jan 2027"

        daytime = datetime(2026, 12, 30, 8, 0, tzinfo=ZoneInfo("Asia/Jakarta"))
        hello = conv.process_message("halo", customer_id=customer["id"], session_id=session["id"], now_dt=daytime)
        assert "TOKO LIBUR" in hello["response"]
        assert "Libur Tahun Baru" in hello["response"]
        assert "Minggu, 3 Jan 2027" in hello["response"]

        order_po = conv.process_message("2", customer_id=customer["id"], session_id=session["id"], now_dt=daytime)
        assert order_po["flow_state"] == "order_items"
        assert "po" in order_po["response"].lower()

        # 2. Tutup sementara + tutup order (allow_po=False)
        svc.set_status(
            is_closed=True,
            reason="Stok habis",
            reopen_date="2027-01-02",
            allow_po=False,
            updated_by="admin-ui",
        )
        conv.process_message("BATAL", customer_id=customer["id"], session_id=session["id"], now_dt=daytime)
        blocked_order = conv.process_message("2", customer_id=customer["id"], session_id=session["id"], now_dt=daytime)
        assert blocked_order["flow_state"] is None
        assert "sementara *ditutup*" in blocked_order["response"].lower()
        assert "Stok habis" in blocked_order["response"]

        # Overview API ikut membawa store_status
        ov = build_overview_payload(scope="active")
        assert ov["store_status"]["is_closed"] is True
    finally:
        svc.set_status(
            is_closed=original["is_closed"],
            reason=original["reason"],
            reopen_date=original["reopen_date"],
            allow_po=original["allow_po"],
            updated_by="test-restore",
        )
        repository.delete_customer(customer["id"])


def test_generate_orders_csv_excel_bom_and_formula_escape():
    orders = [
        {
            "order_code": "O-10",
            "created_at_label": "30 Des 2026, 09:00",
            "closed_at_label": "30 Des 2026, 10:00",
            "status": "completed",
            "payment_status": "paid",
            "buyer_type": "retail",
            "display_name": "=SUM(A1:A2)",
            "phone_number": "6281234567890",
            "items_text": "Paha 1 kg",
            "cut_notes": "Potong rendang",
            "fulfillment_method": "delivery",
            "delivery_address": "Jl. Mawar No. 1",
            "schedule_type": "today",
            "estimated_total": 130000,
            "final_subtotal": 132000,
            "shipping_fee": 15000,
            "final_total": 147000,
        },
        {
            "order_code": "O-11",
            "created_at_label": "30 Des 2026, 09:15",
            "closed_at_label": "-",
            "status": "cancelled",
            "payment_status": "unpaid",
            "buyer_type": "b2b",
            "display_name": "Warung Soto",
            "phone_number": "6281111111111",
            "items_text": "Sengkel 10 kg",
            "cut_notes": "",
            "fulfillment_method": "lapak",
            "delivery_address": "",
            "schedule_type": "tomorrow",
            "estimated_total": None,
            "final_subtotal": None,
            "shipping_fee": 0,
            "final_total": None,
        },
    ]

    csv_out = generate_orders_csv(orders)
    assert csv_out.startswith("\ufeffKode Order,")
    assert "'=SUM(A1:A2)" in csv_out
    assert "O-10" in csv_out
    assert "147000,Pasti" in csv_out
    assert "O-11" in csv_out
    assert "Batal,-," in csv_out
