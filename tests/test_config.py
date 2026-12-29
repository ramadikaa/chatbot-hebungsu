
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_load_environment_variables(monkeypatch):
    monkeypatch.setenv("APP_NAME", "Test Travel Bot")
    monkeypatch.setenv("GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setenv("SESSION_TIMEOUT_MINUTES", "30")

    config = Settings(_env_file=None)

    assert config.app_name == "Test Travel Bot"
    assert config.groq_model == "qwen/qwen3.8-27b"
    assert config.session_timeout_minutes == 30


def test_settings_default_paths():
    config = Settings(_env_file=None)

    assert isinstance(config.database_path, Path)
    assert isinstance(config.knowledge_base_path, Path)


def test_admin_number_list():
    config = Settings(
        _env_file=None,
        admin_numbers="628123456789,628987654321",
    )

    assert config.admin_number_list == [
        "628123456789",
        "628987654321",
    ]


def test_empty_admin_numbers():
    config = Settings(_env_file=None, admin_numbers="")

    assert config.admin_number_list == []


def test_he_bungsu_defaults():
    config = Settings(_env_file=None)

    assert config.app_name == "PD. Daging Sapi HE Bungsu WhatsApp Chatbot"
    assert config.whatsapp_provider == "waha"
    assert config.waha_base_url == "http://localhost:3000"
    assert config.waha_session == "default"
    assert config.ai_enabled is True
    assert config.ai_max_tokens == 350
    assert config.ai_history_limit == 6
    assert config.order_cutoff_hour == 10
    assert config.timezone == "Asia/Jakarta"


def test_invalid_whatsapp_provider_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, whatsapp_provider="telegram")


def test_invalid_cutoff_hour_and_ai_limits_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, order_cutoff_hour=24)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_max_tokens=10)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_history_limit=0)
