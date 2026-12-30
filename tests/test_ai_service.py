import json

import pytest

from app.core.config import settings
from app.database.connection import get_connection
from app.services.ai_service import AIService
from app.services.promo_service import PromoService
from scripts.seed_products import seed_products


def test_ai_context_is_compact_and_he_bungsu_branded():
    seed_products()
    service = AIService()
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"pesan {i}"} for i in range(12)]

    messages = service.build_messages("daging buat rendang apa ya?", conversation_history=history)

    assert messages[0]["role"] == "system"
    system_content = messages[0]["content"]
    assert "PD. Daging Sapi HE Bungsu" in system_content
    assert "Nusantara Travel" not in system_content
    assert "CONTEXT:" in system_content

    json_part = system_content.split("CONTEXT:", 1)[1]
    assert "\n  " not in json_part  # compact JSON, no indent=2 bloat
    ctx = json.loads(json_part)
    assert len(ctx["produk"]) == 9
    assert len(ctx["faq"]) <= 2

    # 1 system + ai_history_limit + 1 current user
    assert len(messages) == 1 + settings.ai_history_limit + 1
    assert messages[-1]["content"] == "daging buat rendang apa ya?"


def test_ai_context_includes_active_promo():
    promo_svc = PromoService()
    old = promo_svc.list_active_promos(include_sold_out=True)
    try:
        promo_svc.set_promo("Promo Rendang Hemat Rp250.000")
        service = AIService()
        messages = service.build_messages("ada promo rendang?")
        json_part = messages[0]["content"].split("CONTEXT:", 1)[1]
        ctx = json.loads(json_part)
        assert ctx["promo"] == "Promo Rendang Hemat Rp250.000"

        promo_svc.add_promo("Promo Ojol 130rb", max_orders=3, fulfillment_scope="delivery")
        messages2 = service.build_messages("promo apa yang bisa lewat ojol?")
        ctx2 = json.loads(messages2[0]["content"].split("CONTEXT:", 1)[1])
        assert "1. Promo Rendang Hemat Rp250.000" in ctx2["promo"]
        assert "2. Promo Ojol 130rb" in ctx2["promo"]
        assert "khusus diantar/ojol" in ctx2["promo"].lower()
        assert "sisa 3 slot" in ctx2["promo"].lower()
    finally:
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM promos WHERE content IN ('Promo Rendang Hemat Rp250.000', 'Promo Ojol 130rb')"
            )
            for row in old:
                conn.execute("UPDATE promos SET is_active = 1 WHERE id = ?", (row["id"],))
            conn.commit()
        finally:
            conn.close()


@pytest.mark.asyncio
async def test_ai_disabled_skips_groq_call(monkeypatch):
    monkeypatch.setattr(settings, "ai_enabled", False)
    service = AIService()
    result = await service.generate_response("halo tanya dong")
    assert result["success"] is False
    assert result["error_code"] == "AI_DISABLED"
