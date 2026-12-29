"""Seed data contoh katalog daging sapi untuk PD. Daging Sapi HE Bungsu.

Catatan: seluruh harga dan status stok di bawah adalah DATA CONTOH
dan akan diganti setelah data asli pemilik toko diterima.
"""

from typing import Any

from app.database.connection import database_transaction, initialize_database


SEED_PRODUCTS: list[dict[str, Any]] = [
    {
        "code": "HAS_DALAM",
        "name": "Has Dalam (Tenderloin)",
        "category": "daging",
        "price_per_kg": 150000,
        "min_order_kg": 0.5,
        "stock_status": "available",
        "cooking_notes": "Steak, tumis, empal",
        "b2b_note": "Hubungi admin untuk order >=10 kg",
        "sort_order": 1,
    },
    {
        "code": "HAS_LUAR",
        "name": "Has Luar (Sirloin)",
        "category": "daging",
        "price_per_kg": 140000,
        "min_order_kg": 0.5,
        "stock_status": "available",
        "cooking_notes": "Steak, tumis, yakiniku",
        "b2b_note": "Hubungi admin untuk order >=10 kg",
        "sort_order": 2,
    },
    {
        "code": "PAHA",
        "name": "Daging Paha / Rendang",
        "category": "daging",
        "price_per_kg": 130000,
        "min_order_kg": 0.5,
        "stock_status": "available",
        "cooking_notes": "Rendang, semur, dendeng",
        "b2b_note": "Tersedia harga langganan usaha",
        "sort_order": 3,
    },
    {
        "code": "SENGKEL",
        "name": "Sengkel (Shank)",
        "category": "daging",
        "price_per_kg": 130000,
        "min_order_kg": 0.5,
        "stock_status": "low",
        "cooking_notes": "Soto, rawon, bakso",
        "b2b_note": None,
        "sort_order": 4,
    },
    {
        "code": "SANDUNG",
        "name": "Sandung Lamur (Brisket)",
        "category": "daging",
        "price_per_kg": 115000,
        "min_order_kg": 0.5,
        "stock_status": "available",
        "cooking_notes": "Soto betawi, rawon, sop",
        "b2b_note": None,
        "sort_order": 5,
    },
    {
        "code": "TETELAN",
        "name": "Tetelan Sapi",
        "category": "daging",
        "price_per_kg": 75000,
        "min_order_kg": 0.5,
        "stock_status": "out_of_stock",
        "cooking_notes": "Kuah sop, bakso, soto",
        "b2b_note": None,
        "sort_order": 6,
    },
    {
        "code": "TULANG",
        "name": "Tulang Sop / Iga",
        "category": "tulang",
        "price_per_kg": 95000,
        "min_order_kg": 1.0,
        "stock_status": "available",
        "cooking_notes": "Sop iga, konro, kaldu",
        "b2b_note": None,
        "sort_order": 7,
    },
    {
        "code": "GILING",
        "name": "Daging Giling",
        "category": "giling",
        "price_per_kg": 135000,
        "min_order_kg": 0.5,
        "stock_status": "available",
        "cooking_notes": "Bakso, burger, perkedel",
        "b2b_note": "Bisa request tanpa lemak",
        "sort_order": 8,
    },
    {
        "code": "HATI",
        "name": "Hati Sapi",
        "category": "jeroan",
        "price_per_kg": 85000,
        "min_order_kg": 0.5,
        "stock_status": "available",
        "cooking_notes": "Sambal goreng, rendang",
        "b2b_note": "Stok mengikuti harian",
        "sort_order": 9,
    },
]


def seed_products(updated_by: str = "seed") -> dict[str, int]:
    """Memasukkan data produk contoh secara idempotent (tanpa menimpa update admin)."""
    initialize_database()
    inserted = 0

    with database_transaction() as connection:
        for item in SEED_PRODUCTS:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO products (
                    code, name, category, price_per_kg, min_order_kg,
                    stock_status, cooking_notes, b2b_note, sort_order,
                    is_active, updated_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    item["code"],
                    item["name"],
                    item["category"],
                    item["price_per_kg"],
                    item["min_order_kg"],
                    item["stock_status"],
                    item["cooking_notes"],
                    item["b2b_note"],
                    item["sort_order"],
                    updated_by,
                ),
            )
            inserted += cursor.rowcount

        total = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]

    return {"inserted": inserted, "total": total}


if __name__ == "__main__":
    result = seed_products()
    print(
        f"Seed selesai: {result['inserted']} produk baru ditambahkan, "
        f"total {result['total']} produk."
    )
