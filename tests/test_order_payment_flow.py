import uuid

import pytest

from app.database import repository
from app.database.connection import migrate_orders_payment_columns
from app.services.knowledge_service import KnowledgeService
from app.services.order_service import OrderService


def test_migrate_orders_payment_columns_is_idempotent():
    migrate_orders_payment_columns()
    second = migrate_orders_payment_columns()
    assert second == []


def test_confirm_order_pricing_delivery_and_lapak_validation():
    migrate_orders_payment_columns()
    phone = f"62891{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(phone, "Pembeli Test")
    svc = OrderService()
    try:
        session = repository.create_session(customer["id"])
        created_delivery = svc.create_order(
            customer_id=customer["id"],
            session_id=session["id"],
            items_text="Daging paha 1 kg",
            fulfillment_method="delivery",
            delivery_address="Jl. Mawar No. 5",
            schedule_type="today",
            estimated_total=130000,
            create_ticket=False,
        )
        code_del = created_delivery["order"]["order_code"]

        with pytest.raises(ValueError):
            svc.confirm_order_pricing(code_del, final_subtotal=0, shipping_fee=10000)
        with pytest.raises(ValueError):
            svc.confirm_order_pricing(code_del, final_subtotal=130000, shipping_fee=-5000)

        confirmed = svc.confirm_order_pricing(code_del, final_subtotal=132000, shipping_fee=15000)
        assert confirmed["status"] == "confirmed"
        assert confirmed["final_subtotal"] == 132000
        assert confirmed["shipping_fee"] == 15000
        assert confirmed["final_total"] == 147000
        assert confirmed["payment_status"] == "unpaid"
        assert confirmed["confirmed_at"] is not None

        company = KnowledgeService().get_company_info()
        bill = svc.format_payment_bill(confirmed, company)
        assert code_del in bill
        assert "Rp132.000" in bill
        assert "Ongkir" in bill
        assert "Rp15.000" in bill
        assert "Rp147.000" in bill
        assert "Transfer Bank" in bill
        assert "PD. Daging Sapi HE Bungsu" in bill

        # Lapak order selalu memaksa shipping_fee = 0
        created_lapak = svc.create_order(
            customer_id=customer["id"],
            session_id=session["id"],
            items_text="Sengkel 1 kg",
            fulfillment_method="lapak",
            schedule_type="today",
            estimated_total=130000,
            create_ticket=False,
        )
        code_lapak = created_lapak["order"]["order_code"]
        confirmed_lapak = svc.confirm_order_pricing(code_lapak, final_subtotal=128000, shipping_fee=20000)
        assert confirmed_lapak["shipping_fee"] == 0
        assert confirmed_lapak["final_total"] == 128000

        bill_lapak = svc.format_payment_bill(confirmed_lapak, company)
        assert "Ongkir" not in bill_lapak
        assert "Rp128.000" in bill_lapak

        # Opsi B: paid / cod langsung completed
        paid = svc.mark_order_payment(code_del, "paid")
        assert paid["status"] == "completed"
        assert paid["payment_status"] == "paid"
        assert paid["paid_at"] is not None
        assert paid["closed_at"] is not None

        cod = svc.mark_order_payment(code_lapak, "cod")
        assert cod["status"] == "completed"
        assert cod["payment_status"] == "cod"
        assert cod["paid_at"] is not None

        with pytest.raises(ValueError):
            svc.mark_order_payment(code_lapak, "ngaco")
    finally:
        repository.delete_customer(customer["id"])


def test_admin_order_notification_includes_konfirmasi_hint():
    svc = OrderService()
    notif = svc.format_admin_order_notification(
        order={
            "order_code": "O-99",
            "buyer_type": "retail",
            "items_text": "Paha 1 kg",
            "fulfillment_method": "delivery",
            "delivery_address": "Jl. Melati",
            "schedule_type": "today",
            "estimated_total": 130000,
        },
        customer_phone="6281234567890",
        customer_name="Budi",
    )
    assert "KONFIRMASI O-99 <harga_daging> [ongkir]" in notif
