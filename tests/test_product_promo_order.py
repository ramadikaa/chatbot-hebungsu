import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.database import repository
from app.database.connection import get_connection
from app.services.knowledge_service import KnowledgeService
from app.services.order_service import OrderService
from app.services.product_service import ProductService
from app.services.promo_service import PromoService
from app.services.response_builder import (
    ResponseBuilder,
    get_waktu_label,
    is_after_order_cutoff,
    is_outside_business_hours,
)
from scripts.seed_products import seed_products


def test_product_service_estimate_and_catalog_format():
    seed_products()
    svc = ProductService()

    total, items = svc.estimate_items_total("Daging paha 1 kg sama daging giling 0,5 kg")
    assert total == 197500
    assert len(items) == 2

    catalog_text = svc.format_catalog_text()
    assert "Has Dalam" in catalog_text
    assert "Rp130.000/kg" in catalog_text
    assert "Update terakhir:" in catalog_text
    assert any(label in catalog_text for label in ("Tersedia", "Menipis", "Habis"))


def test_product_service_update_price_stock_and_bulk():
    seed_products()
    svc = ProductService()
    original_paha = svc.get_product_by_code("PAHA")
    original_sengkel = svc.get_product_by_code("SENGKEL")

    try:
        updated = svc.update_price("PAHA", 135000, updated_by="628111111111")
        assert updated["price_per_kg"] == 135000

        stock_updated = svc.update_stock_status("SENGKEL", "HABIS", updated_by="628111111111")
        assert stock_updated["stock_status"] == "out_of_stock"

        bulk = svc.bulk_update(
            [
                "PAHA 132000 TERSEDIA",
                "SENGKEL 130000 MENIPIS",
                "KODE_SALAH 100000 HABIS",
                "PAHA BUKANANGKA",
            ],
            updated_by="628111111111",
        )
        assert len(bulk["updated"]) == 2
        assert len(bulk["errors"]) == 2

        with pytest.raises(ValueError):
            svc.update_stock_status("PAHA", "NGACO")
    finally:
        svc.update_price("PAHA", original_paha["price_per_kg"])
        svc.update_stock_status("PAHA", original_paha["stock_status"])
        svc.update_price("SENGKEL", original_sengkel["price_per_kg"])
        svc.update_stock_status("SENGKEL", original_sengkel["stock_status"])


def test_promo_service_set_get_and_clear():
    svc = PromoService()
    old = svc.get_active_promo()
    try:
        svc.clear_promo()
        assert svc.get_active_promo() is None

        created = svc.set_promo("Paket Rendang 2 kg Rp250.000", updated_by="628111111111")
        assert created["is_active"] == 1
        assert svc.get_active_promo()["content"] == "Paket Rendang 2 kg Rp250.000"

        cleared = svc.clear_promo()
        assert cleared == 1
        assert svc.get_active_promo() is None
    finally:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM promos WHERE content = 'Paket Rendang 2 kg Rp250.000'")
            if old:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (old["id"],))
            conn.commit()
        finally:
            conn.close()


def test_order_service_create_list_and_update():
    phone = f"62855{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Budi Order Test")
    try:
        session = repository.create_session(customer["id"])
        svc = OrderService()
        created = svc.create_order(
            customer_id=customer["id"],
            session_id=session["id"],
            items_text="Daging Paha 1 kg",
            cut_notes="Potong rendang",
            fulfillment_method="delivery",
            delivery_address="Jl. Melati No. 12",
            schedule_type="tomorrow",
            schedule_note="pagi jam 7",
            estimated_total=130000,
        )
        order = created["order"]
        ticket = created["ticket"]
        assert order["order_code"].startswith("O-")
        assert order["ticket_id"] == ticket["id"]

        notif = svc.format_admin_order_notification(order, phone, "Budi")
        assert order["order_code"] in notif
        assert "Jl. Melati No. 12" in notif
        assert "Promo aktif:" not in notif

        summary_with_promo = svc.format_order_summary(
            {"items_text": "Paha 2 kg", "fulfillment_method": "lapak", "schedule_type": "today", "estimated_total": 260000},
            active_promo="Paket Rendang 2 kg Rp250.000",
        )
        assert "Promo aktif: Paket Rendang 2 kg Rp250.000" in summary_with_promo

        notif_with_promo = svc.format_admin_order_notification(
            order, phone, "Budi", active_promo="Paket Rendang 2 kg Rp250.000"
        )
        assert "Promo aktif: Paket Rendang 2 kg Rp250.000" in notif_with_promo

        active_codes = [o["order_code"] for o in svc.list_active_orders()]
        assert order["order_code"] in active_codes

        done = svc.update_order_status(order["order_code"], "completed")
        assert done["status"] == "completed"
        assert svc.get_latest_active_order(customer["id"]) is None

        # Order eceran tanpa tiket (bot tetap aktif)
        retail = svc.create_order(
            customer_id=customer["id"],
            session_id=session["id"],
            items_text="Sengkel 1 kg",
            fulfillment_method="lapak",
            schedule_type="today",
            create_ticket=False,
        )
        assert retail["ticket"] is None
        assert retail["order"]["ticket_id"] is None
        latest = svc.get_latest_active_order(customer["id"])
        assert latest is not None
        assert latest["order_code"] == retail["order"]["order_code"]
    finally:
        repository.delete_customer(customer["id"])


def test_response_builder_anti_repeat_and_hours():
    knowledge = KnowledgeService()
    builder = ResponseBuilder(knowledge)
    ctx = {}

    first = builder.pick_variation("promo_empty", context=ctx)
    second = builder.pick_variation("promo_empty", context=ctx)
    assert first != second

    company = knowledge.get_company_info()
    tz = ZoneInfo("Asia/Jakarta")
    assert get_waktu_label(datetime(2026, 12, 29, 6, 0, tzinfo=tz)) == "pagi"
    assert get_waktu_label(datetime(2026, 12, 29, 13, 0, tzinfo=tz)) == "siang"
    assert get_waktu_label(datetime(2026, 12, 29, 21, 0, tzinfo=tz)) == "malam"
    assert is_outside_business_hours(company, datetime(2026, 12, 29, 21, 0, tzinfo=tz)) is True
    assert is_outside_business_hours(company, datetime(2026, 12, 29, 7, 0, tzinfo=tz)) is False
    assert is_after_order_cutoff(company, datetime(2026, 12, 29, 10, 0, tzinfo=tz)) is True
    assert is_after_order_cutoff(company, datetime(2026, 12, 29, 9, 59, tzinfo=tz)) is False
