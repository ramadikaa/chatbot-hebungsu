import uuid

import pytest
from pydantic import SecretStr

from app.api.admin_ui import (
    build_overview_payload,
    create_session_token,
    verify_admin_password,
    verify_session_token,
)
from app.core.config import settings
from app.database.connection import get_connection
from app.services.product_service import ProductService
from scripts.seed_products import seed_products


def test_admin_ui_auth_fail_closed_when_password_missing(monkeypatch):
    monkeypatch.setattr(settings, "admin_dashboard_password", None)
    monkeypatch.setattr(settings, "admin_session_secret", None)

    assert verify_admin_password("apa-saja") is False
    assert verify_session_token("admin.9999999999.sig") is False


def test_admin_ui_password_and_signed_session_token(monkeypatch):
    monkeypatch.setattr(settings, "admin_dashboard_password", SecretStr("rahasia-kuat"))
    monkeypatch.setattr(settings, "admin_session_secret", SecretStr("signing-key"))

    assert verify_admin_password("rahasia-kuat") is True
    assert verify_admin_password("salah") is False

    token = create_session_token(now_ts=1000)
    assert verify_session_token(token, now_ts=1500) is True
    assert verify_session_token(token + "x", now_ts=1500) is False
    assert verify_session_token(token, now_ts=1000 + 8 * 24 * 3600) is False


def test_create_and_toggle_product():
    seed_products()
    svc = ProductService()
    code = f"TST_{uuid.uuid4().hex[:5].upper()}"
    try:
        created = svc.create_product(
            code=code.lower(),
            name="Babat Test",
            price_per_kg=65000,
            min_order_kg=0.5,
            category="jeroan",
            cooking_notes="Soto babat",
        )
        assert created["code"] == code
        assert created["is_active"] == 1

        with pytest.raises(ValueError):
            svc.create_product(code=code, name="Duplikat", price_per_kg=50000)

        hidden = svc.set_product_active(code, False)
        assert hidden["is_active"] == 0
        assert svc.get_product_by_code(code)["is_active"] == 0
    finally:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM products WHERE code = ?", (code,))
            conn.commit()
        finally:
            conn.close()


def test_build_overview_payload_shape():
    seed_products()
    data = build_overview_payload(scope="active")

    assert "summary" in data
    assert "products" in data
    assert "orders" in data
    assert "standalone_tickets" in data
    assert data["summary"]["total_products"] >= 9
