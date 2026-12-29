from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.routers.intent_router import IntentRouter
from app.services.webhook_processor import WebhookProcessor
from pydantic import SecretStr


def test_greeting_triggers_start_intent():
    router = IntentRouter()
    for text in ("Halo", "hai", "Selamat pagi"):
        assert router.classify(text)["intent"] == "START"


def _build_processor(intent: str, fonnte=None):
    customer_service = MagicMock()
    session_service = MagicMock()
    message_service = MagicMock()
    conversation_service = MagicMock()
    admin_service = MagicMock()

    customer_service.normalize_phone_number.return_value = "628123456789"
    customer_service.get_or_create_customer.return_value = {"id": 1}
    session_service.get_or_create_session.return_value = {"id": 10}
    message_service.save_message.return_value = {"id": 99}
    message_service.get_conversation_history.return_value = []
    conversation_service.process_message_async = AsyncMock(
        return_value={"intent": intent, "response": "teks bot"}
    )
    admin_service.is_admin.return_value = False
    admin_service.get_active_ticket.return_value = None
    admin_service.request_admin_handover = AsyncMock(
        return_value={
            "ticket": {"id": 5, "ticket_code": "TKT-ABC123"},
            "customer_response": "Tiket TKT-ABC123 dibuat",
        }
    )

    processor = WebhookProcessor(
        customer_service=customer_service,
        session_service=session_service,
        message_service=message_service,
        conversation_service=conversation_service,
        admin_service=admin_service,
        fonnte_service=fonnte,
    )
    return processor, admin_service, message_service


@pytest.fixture(autouse=True)
def _patch_repository(monkeypatch):
    monkeypatch.setattr(
        "app.services.webhook_processor.repository.register_processed_message",
        lambda **kwargs: {"id": 1, "is_duplicate": False},
    )
    monkeypatch.setattr(
        "app.services.webhook_processor.repository.update_processed_message_status",
        lambda **kwargs: None,
    )


@pytest.mark.asyncio
async def test_admin_intent_creates_ticket():
    processor, admin_service, _ = _build_processor("ADMIN")

    result = await processor.process_incoming_message(
        {"sender": "628123456789", "message": "admin", "id": "m1"}
    )

    admin_service.request_admin_handover.assert_awaited_once()
    assert result["response"] == "Tiket TKT-ABC123 dibuat"


@pytest.mark.asyncio
async def test_reply_is_sent_and_marked_sent_when_fonnte_configured():
    fonnte = MagicMock()
    fonnte.api_token = "token"
    fonnte.send_message = AsyncMock(return_value={"success": True})
    processor, _, message_service = _build_processor("MENU", fonnte)

    await processor.process_incoming_message(
        {"sender": "628123456789", "message": "menu", "id": "m2"}
    )

    fonnte.send_message.assert_awaited_once_with(
        target="628123456789", message="teks bot"
    )
    message_service.update_message_status.assert_any_call(99, "sent")


@pytest.mark.asyncio
async def test_reply_stays_pending_without_fonnte_token():
    fonnte = MagicMock()
    fonnte.api_token = None
    fonnte.send_message = AsyncMock()
    processor, _, _ = _build_processor("MENU", fonnte)

    await processor.process_incoming_message(
        {"sender": "628123456789", "message": "menu", "id": "m3"}
    )

    fonnte.send_message.assert_not_awaited()


def test_webhook_secret_enforced(monkeypatch):
    monkeypatch.setattr(
        settings, "fonnte_webhook_secret", SecretStr("rahasia")
    )
    monkeypatch.setattr(
        "app.api.webhook.webhook_processor.process_incoming_message",
        AsyncMock(return_value={"success": True}),
    )
    client = TestClient(app)
    body = {"sender": "628123456789", "message": "menu"}

    assert client.post("/webhook/fonnte", json=body).status_code == 403
    assert (
        client.post("/webhook/fonnte?secret=salah", json=body).status_code
        == 403
    )
    assert (
        client.post("/webhook/fonnte?secret=rahasia", json=body).status_code
        == 200
    )


def test_waha_webhook_hmac_enforced(monkeypatch):
    import hashlib
    import hmac
    import json

    secret = "waha-rahasia"
    monkeypatch.setattr(settings, "waha_webhook_hmac_key", SecretStr(secret))
    monkeypatch.setattr(
        "app.api.webhook.webhook_processor.process_incoming_message",
        AsyncMock(return_value={"success": True, "response": "ok"}),
    )
    client = TestClient(app)
    raw = json.dumps(
        {
            "event": "message",
            "payload": {
                "id": "w1",
                "from": "628123456789@c.us",
                "chatId": "628123456789@c.us",
                "body": "menu",
                "fromMe": False,
            },
        }
    ).encode("utf-8")
    good_sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha512).hexdigest()

    assert client.post("/webhook/waha", content=raw, headers={"Content-Type": "application/json"}).status_code == 403
    assert client.post("/webhook/waha", content=raw, headers={"Content-Type": "application/json", "X-Webhook-Hmac": "salah"}).status_code == 403
    assert client.post("/webhook/waha", content=raw, headers={"Content-Type": "application/json", "X-Webhook-Hmac": good_sig}).status_code == 200
