import logging

from app.core.logging import SensitiveDataFilter, setup_logging


def test_sensitive_data_filter_redacts_tokens_and_keys():
    raw = (
        "Gagal panggil Groq dengan gsk_1234567890abcdef "
        "dan Authorization=secret_token_value api_key=my_secret_key"
    )
    redacted = SensitiveDataFilter.redact(raw)

    assert "gsk_1234567890abcdef" not in redacted
    assert "secret_token_value" not in redacted
    assert "my_secret_key" not in redacted
    assert "[REDACTED_GROQ_KEY]" in redacted
    assert "[REDACTED]" in redacted


def test_setup_logging_writes_to_file_without_leaking_secrets(tmp_path):
    log_file = tmp_path / "chatbot_test.log"
    root_logger = logging.getLogger("chatbot")
    root_logger.handlers.clear()

    logger = setup_logging(log_file=log_file)
    logger.info("Webhook diterima dengan token=rahasia123 dan gsk_abcdef123456")

    for handler in logger.handlers:
        handler.flush()

    content = log_file.read_text(encoding="utf-8")
    assert "Webhook diterima" in content
    assert "rahasia123" not in content
    assert "gsk_abcdef123456" not in content
    assert "[REDACTED]" in content
    assert "[REDACTED_GROQ_KEY]" in content

    for handler in list(root_logger.handlers):
        handler.close()
    root_logger.handlers.clear()
