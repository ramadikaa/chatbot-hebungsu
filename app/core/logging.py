import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.config import BASE_DIR, settings


LOGS_DIR = BASE_DIR / "logs"
LOG_FILE_PATH = LOGS_DIR / "chatbot.log"


class SensitiveDataFilter(logging.Filter):
    """Menyaring pola token/API key agar tidak tercatat di log."""

    PATTERNS = (
        re.compile(r"(gsk_[A-Za-z0-9]{10,})"),
        re.compile(r"(?i)(authorization|api[_-]?key|token)\s*[:=]\s*([^\s,;]+)"),
    )

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = self.redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True

    @classmethod
    def redact(cls, text: str) -> str:
        result = cls.PATTERNS[0].sub("[REDACTED_GROQ_KEY]", text)
        result = cls.PATTERNS[1].sub(r"\1=[REDACTED]", result)
        return result


def setup_logging(log_file: Path | None = None) -> logging.Logger:
    """Mengonfigurasi logging terpusat ke console dan file di folder logs/."""
    target_file = log_file or LOG_FILE_PATH
    target_file.parent.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger("chatbot")
    level = logging.DEBUG if settings.app_debug else logging.INFO
    root_logger.setLevel(level)

    if root_logger.handlers:
        return root_logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sensitive_filter = SensitiveDataFilter()

    file_handler = RotatingFileHandler(
        target_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(sensitive_filter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(sensitive_filter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    root_logger.propagate = False

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Mengambil child logger di bawah namespace chatbot."""
    setup_logging()
    return logging.getLogger(f"chatbot.{name}")
