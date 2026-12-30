import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import SecretStr

from app.api.admin_ui import (
    _compute_sales_summary,
    _format_order_ts_wib,
    build_alerts_payload,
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
    assert "history_orders" in data
    assert "sales" in data
    assert "promos" in data
    assert "active_promos_count" in data["summary"]
    assert "standalone_tickets" in data
    assert data["summary"]["total_products"] >= 9
    assert len(data["sales"]["daily"]) == 7


def test_compute_sales_summary_and_wib_conversion():
    # 2026-12-28T18:30:00+00:00 == 2026-12-29 01:30 WIB (masuk hari ini!)
    now_wib = datetime(2026, 12, 29, 20, 0, tzinfo=ZoneInfo("Asia/Jakarta"))
    orders = [
        {
            "status": "completed",
            "estimated_total": 130000,
            "final_total": 147000,  # harus pakai final_total!
            "payment_status": "paid",
            "closed_at": "2026-12-28T18:30:00+00:00",
        },
        {
            "status": "completed",
            "estimated_total": None,  # order promo/grosir tanpa estimasi & tanpa final_total
            "final_total": None,
            "payment_status": "cod",
            "closed_at": "2026-12-29T05:00:00+00:00",
        },
        {
            "status": "completed",
            "estimated_total": 200000,  # order lama tanpa final_total -> fallback estimated_total
            "closed_at": "2026-12-25T03:00:00+00:00",  # bulan ini, 4 hari lalu
        },
        {
            "status": "completed",
            "estimated_total": 500000,
            "closed_at": "2026-11-30T10:00:00+00:00",  # bulan lalu
        },
        {
            "status": "cancelled",
            "estimated_total": 150000,
            "closed_at": "2026-12-29T06:00:00+00:00",
        },
        {
            "status": "waiting_confirmation",
            "estimated_total": 95000,
            "created_at": "2026-12-29T07:00:00+00:00",
        },
    ]

    assert _format_order_ts_wib("2026-12-28T18:30:00+00:00") == "29 Des 2026, 01:30"

    sales = _compute_sales_summary(orders, now_dt=now_wib)
    assert sales["today_completed_count"] == 2
    assert sales["today_revenue_est"] == 147000
    assert sales["month_completed_count"] == 3
    assert sales["month_revenue_est"] == 347000
    assert sales["total_completed_count"] == 4
    assert sales["total_revenue_est"] == 847000
    assert sales["total_cancelled_count"] == 1
    assert sales["unpriced_completed_count"] == 1
    assert sales["finalized_count"] == 1
    assert sales["paid_count"] == 1
    assert sales["cod_count"] == 1
    assert len(sales["daily"]) == 7
    assert sales["daily"][-1]["date"] == "2026-12-29"
    assert sales["daily"][-1]["revenue_est"] == 147000
    assert sales["daily"][-5]["date"] == "2026-12-25"
    assert sales["daily"][-5]["revenue_est"] == 200000


def test_build_alerts_payload_shape():
    alerts = build_alerts_payload()
    assert "latest_order_id" in alerts
    assert "waiting_orders" in alerts
    assert "active_orders" in alerts
    assert "active_tickets" in alerts
