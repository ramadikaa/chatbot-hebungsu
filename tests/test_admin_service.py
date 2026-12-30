import uuid

from app.core.config import settings
from app.database import repository
from app.database.connection import get_connection
from app.services.admin_service import AdminService
from app.services.order_service import OrderService
from app.services.product_service import ProductService
from app.services.promo_service import PromoService
from scripts.seed_products import seed_products


def test_parse_all_he_bungsu_admin_commands():
    admin = AdminService()

    assert admin.parse_admin_command("DAFTAR")["command"] == "DAFTAR"
    assert admin.parse_admin_command("ORDER")["command"] == "ORDER"
    assert admin.parse_admin_command("BANTUAN")["command"] == "BANTUAN"
    assert admin.parse_admin_command("PROMO HAPUS")["command"] == "PROMO_CLEAR"

    p_harga = admin.parse_admin_command("HARGA PAHA 135000")
    assert p_harga == {"command": "HARGA", "code": "PAHA", "raw_price": "135000"}

    p_stok = admin.parse_admin_command("STOK SENGKEL HABIS")
    assert p_stok == {"command": "STOK", "code": "SENGKEL", "raw_status": "HABIS"}

    p_update = admin.parse_admin_command("UPDATE\nPAHA 135000 TERSEDIA\nSENGKEL 130000 HABIS")
    assert p_update["command"] == "UPDATE"
    assert len(p_update["lines"]) == 2

    p_promo = admin.parse_admin_command("PROMO Paket Rendang 2 kg Rp250.000!")
    assert p_promo["command"] == "PROMO_SET"
    assert "Paket Rendang" in p_promo["content"]

    p_balas = admin.parse_admin_command("BALAS O-5 Siap pak, stok aman")
    assert p_balas == {
        "command": "BALAS",
        "ticket_code": "O-5",
        "reply_message": "Siap pak, stok aman",
    }

    assert admin.parse_admin_command("CEK O-5")["ticket_code"] == "O-5"
    assert admin.parse_admin_command("SELESAI T-1")["ticket_code"] == "T-1"
    # Perintah konfirmasi harga pasti & pembayaran
    assert admin.parse_admin_command("KONFIRMASI O-5 195000") == {
        "command": "KONFIRMASI",
        "ticket_code": "O-5",
        "raw_subtotal": "195000",
        "raw_shipping": "0",
    }
    assert admin.parse_admin_command("KONFIRMASI O-5 195.000 15.000") == {
        "command": "KONFIRMASI",
        "ticket_code": "O-5",
        "raw_subtotal": "195.000",
        "raw_shipping": "15.000",
    }
    assert admin.parse_admin_command("LUNAS O-5") == {"command": "LUNAS", "ticket_code": "O-5"}
    assert admin.parse_admin_command("SUDAH BAYAR O-5") == {"command": "LUNAS", "ticket_code": "O-5"}
    assert admin.parse_admin_command("COD O-5") == {"command": "COD", "ticket_code": "O-5"}
    # Format lama tetap kompatibel
    assert admin.parse_admin_command("CEK ORD-A1B2C3")["ticket_code"] == "ORD-A1B2C3"
    assert admin.parse_admin_command("SELESAI TKT-000001")["ticket_code"] == "TKT-000001"


def test_admin_catalog_promo_and_order_commands(monkeypatch):
    seed_products()
    admin_phone = "628111000111"
    monkeypatch.setattr(settings, "admin_numbers", admin_phone)

    admin = AdminService()
    product_svc = ProductService()
    promo_svc = PromoService()
    order_svc = OrderService()

    orig_paha = product_svc.get_product_by_code("PAHA")
    orig_sengkel = product_svc.get_product_by_code("SENGKEL")
    orig_promos = promo_svc.list_active_promos(include_sold_out=True)

    cust_phone = f"62888{uuid.uuid4().int % 10000000:07d}"
    customer = repository.create_customer(cust_phone, "Admin Flow Customer")

    try:
        # DAFTAR
        daftar = admin._execute_catalog_or_promo_command({"command": "DAFTAR"}, admin_phone)
        assert daftar["success"] is True
        assert "PAHA" in daftar["response"]

        # HARGA
        harga = admin._execute_catalog_or_promo_command(
            admin.parse_admin_command("HARGA PAHA 135000"),
            admin_phone,
        )
        assert harga["success"] is True
        assert product_svc.get_product_by_code("PAHA")["price_per_kg"] == 135000

        # STOK
        stok = admin._execute_catalog_or_promo_command(
            admin.parse_admin_command("STOK SENGKEL HABIS"),
            admin_phone,
        )
        assert stok["success"] is True
        assert product_svc.get_product_by_code("SENGKEL")["stock_status"] == "out_of_stock"

        # UPDATE multi-baris
        upd = admin._execute_catalog_or_promo_command(
            admin.parse_admin_command("UPDATE\nPAHA 132000 TERSEDIA\nSENGKEL 130000 MENIPIS"),
            admin_phone,
        )
        assert upd["success"] is True
        assert upd["updated_count"] == 2

        # PROMO set & clear
        p_set = admin._execute_catalog_or_promo_command(
            admin.parse_admin_command("PROMO Test Promo Hebat"),
            admin_phone,
        )
        assert p_set["success"] is True
        assert promo_svc.get_active_promo()["content"] == "Test Promo Hebat"

        p_clr = admin._execute_catalog_or_promo_command(
            admin.parse_admin_command("PROMO HAPUS"),
            admin_phone,
        )
        assert p_clr["success"] is True
        assert promo_svc.get_active_promo() is None

        # ORDER list & resolve ORD-xxx
        session = repository.create_session(customer["id"])
        created = order_svc.create_order(
            customer_id=customer["id"],
            session_id=session["id"],
            items_text="Paha 1 kg",
            fulfillment_method="lapak",
            schedule_type="tomorrow",
        )
        ord_code = created["order"]["order_code"]
        order_list = admin._execute_catalog_or_promo_command({"command": "ORDER"}, admin_phone)
        assert ord_code in order_list["response"]

        resolved_ticket, resolved_order = admin._resolve_ticket_and_order(ord_code)
        assert resolved_ticket["id"] == created["ticket"]["id"]
        assert resolved_order["order_code"] == ord_code

        # Order eceran tanpa tiket tetap bisa di-resolve lewat kode O-x
        retail = order_svc.create_order(
            customer_id=customer["id"],
            session_id=session["id"],
            items_text="Tetelan 0,5 kg",
            fulfillment_method="lapak",
            schedule_type="today",
            create_ticket=False,
        )
        r_ticket, r_order = admin._resolve_ticket_and_order(retail["order"]["order_code"])
        assert r_ticket is None
        assert r_order["order_code"] == retail["order"]["order_code"]
    finally:
        product_svc.update_price("PAHA", orig_paha["price_per_kg"])
        product_svc.update_stock_status("PAHA", orig_paha["stock_status"])
        product_svc.update_price("SENGKEL", orig_sengkel["price_per_kg"])
        product_svc.update_stock_status("SENGKEL", orig_sengkel["stock_status"])
        conn = get_connection()
        try:
            conn.execute("DELETE FROM promos WHERE content = 'Test Promo Hebat'")
            for row in orig_promos:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (row["id"],))
            conn.commit()
        finally:
            conn.close()
        repository.delete_customer(customer["id"])
