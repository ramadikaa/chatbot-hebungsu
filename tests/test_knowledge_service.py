import pytest

from app.services.knowledge_service import KnowledgeService


def test_get_company_info():
    service = KnowledgeService()
    company = service.get_company_info()

    assert company["company_name"] == "PD. Daging Sapi HE Bungsu"
    assert "lapak" in company["locations"]
    assert "warehouse" in company["locations"]
    assert company["order_policy"]["same_day_cutoff_hour"] == 10


def test_get_bot_config_and_main_menu():
    service = KnowledgeService()
    config = service.get_bot_config()
    menu = service.get_main_menu()

    assert len(menu) == 8
    assert [item["id"] for item in menu] == [str(i) for i in range(1, 9)]
    assert any("Promo" in item["label"] for item in menu)
    assert config["ai_settings"]["max_tokens"] == 350
    assert config["admin"]["order_prefix"] == "ORD"
    assert config["admin"]["ticket_prefix"] == "TKT"
    for msg_key in (
        "order_step_1_items",
        "order_step_2_cut",
        "order_step_3_fulfillment",
        "order_step_4_schedule",
        "order_step_4_after_cutoff",
        "order_confirm_hint",
        "b2b_prompt",
        "ai_unavailable",
        "unknown_menu",
        "help",
    ):
        assert msg_key in config["messages"]


def test_get_variations_returns_multiple_options():
    service = KnowledgeService()

    for key in (
        "greeting_openers",
        "catalog_intros",
        "catalog_outros",
        "promo_intros",
        "promo_empty",
        "outside_hours",
        "order_confirmed",
        "order_cancelled",
        "b2b_submitted",
        "admin_handover",
        "thank_you",
        "fallback",
    ):
        items = service.get_variations(key)
        assert len(items) >= 3, f"Variasi {key} minimal 3 pilihan"

    assert service.get_variations("tidak_ada") == []


def test_search_faq_matches_butcher_domain():
    service = KnowledgeService()

    results = service.search_faq("Bagaimana cara pesan daging lewat WA?")
    assert len(results) > 0
    assert results[0]["faq_id"] == "FAQ001"

    po_results = service.search_faq("Bisa pre order buat besok?")
    assert len(po_results) > 0
    assert po_results[0]["faq_id"] == "FAQ002"

    cut_results = service.search_faq("daging yang enak buat rendang apa ya?")
    assert len(cut_results) > 0
    assert cut_results[0]["faq_id"] == "FAQ009"

    req_cut = service.search_faq("bisa minta potong rendang?")
    assert len(req_cut) > 0
    assert req_cut[0]["faq_id"] == "FAQ003"

    assert len(service.get_faqs()) == 14
    assert service.search_faq("") == []


def test_invalid_json_handled_safely(tmp_path):
    (tmp_path / "faq.json").write_text(
        '[{"faq_id": "FAQ001", invalid}]',
        encoding="utf-8",
    )

    service = KnowledgeService(knowledge_dir=tmp_path)

    with pytest.raises(ValueError, match="Format JSON tidak valid"):
        service.get_faqs()


def test_missing_file_raises_file_not_found(tmp_path):
    service = KnowledgeService(knowledge_dir=tmp_path)

    with pytest.raises(FileNotFoundError):
        service.get_company_info()
