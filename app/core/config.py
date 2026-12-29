
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / "app" / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_ignore_empty=True,
    )

    # Application
    app_name: str = "PD. Daging Sapi HE Bungsu WhatsApp Chatbot"
    app_env: str = "development"
    app_debug: bool = True
    timezone: str = "Asia/Jakarta"
    order_cutoff_hour: int = Field(default=10, ge=0, le=23)

    # AI - Groq
    ai_enabled: bool = True
    groq_api_key: SecretStr | None = None
    groq_model: str = "qwen/qwen3.8-27b"
    groq_timeout_seconds: int = 30
    ai_max_tokens: int = Field(default=350, ge=50, le=2000)
    ai_history_limit: int = Field(default=6, ge=1, le=20)

    # WhatsApp Provider (utama: waha, cadangan: fonnte)
    whatsapp_provider: Literal["waha", "fonnte"] = "waha"
    waha_base_url: str = "http://localhost:3000"
    waha_session: str = "default"
    waha_api_key: SecretStr | None = None
    waha_webhook_hmac_key: SecretStr | None = None

    # WhatsApp - Fonnte (cadangan)
    fonnte_api_token: SecretStr | None = None
    fonnte_webhook_secret: SecretStr | None = None
    admin_numbers: str = ""

    # Web Admin Dashboard (/admin)
    admin_dashboard_password: SecretStr | None = None
    admin_session_secret: SecretStr | None = None

    # Session, retention and anti-ban guard
    session_timeout_minutes: int = 30
    message_retention_days: int = 30
    ticket_auto_close_hours: int = Field(default=12, ge=1, le=168)
    typing_delay_enabled: bool = True
    typing_delay_min_seconds: float = Field(default=1.0, ge=0.0, le=10.0)
    typing_delay_max_seconds: float = Field(default=2.2, ge=0.0, le=15.0)
    outbound_min_interval_seconds: float = Field(default=0.8, ge=0.0, le=10.0)
    rate_limit_max_per_minute: int = Field(default=8, ge=1, le=60)

    # Storage
    database_path: Path = BASE_DIR / "data" / "chatbot.db"
    knowledge_base_path: Path = BASE_DIR / "knowledge"

    @property
    def admin_number_list(self) -> list[str]:
        """Mengubah daftar nomor admin menjadi list."""
        return [
            number.strip()
            for number in self.admin_numbers.split(",")
            if number.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Mengambil konfigurasi aplikasi."""
    return Settings()


settings = get_settings()
