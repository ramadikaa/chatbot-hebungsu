
from app.database.repository import (
    create_customer,
    get_customer_by_id,
    get_customer_by_phone,
    update_customer,
    delete_customer,
)


def test_customer_crud():
    # CREATE
    customer = create_customer(
        phone_number="6281234567890",
        display_name="Test Customer",
    )

    customer_id = customer["id"]

    assert customer["phone_number"] == "6281234567890"
    assert customer["display_name"] == "Test Customer"

    # READ BY ID
    result = get_customer_by_id(customer_id)

    assert result is not None
    assert result["id"] == customer_id

    # READ BY PHONE
    result = get_customer_by_phone("6281234567890")

    assert result is not None
    assert result["display_name"] == "Test Customer"

    # UPDATE
    updated = update_customer(
        customer_id,
        "Updated Customer",
    )

    assert updated["display_name"] == "Updated Customer"

    # DELETE
    deleted = delete_customer(customer_id)

    assert deleted is True

    # VERIFY DELETE
    result = get_customer_by_id(customer_id)

    assert result is None
