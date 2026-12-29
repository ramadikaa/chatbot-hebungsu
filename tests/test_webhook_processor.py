
import pytest
from unittest.mock import MagicMock, AsyncMock

from app.services.webhook_processor import WebhookProcessor


@pytest.fixture
def processor(monkeypatch):
    customer_service = MagicMock()
    session_service = MagicMock()
    message_service = MagicMock()
    conversation_service = MagicMock()

    customer_service.normalize_phone_number.return_value = (
        "628123456789"
    )

    customer_service.get_or_create_customer.return_value = {
        "id": 1,
        "phone_number": "628123456789",
        "display_name": "Rama",
    }

    session_service.get_or_create_session.return_value = {
        "id": 10,
        "customer_id": 1,
        "status": "active",
    }

    session_service.update_activity.return_value = {
        "id": 10,
        "status": "active",
    }

    message_service.save_message.side_effect = [
        {"id": 100, "content": "Halo", "status": "received"},
        {"id": 101, "content": "Halo juga", "status": "pending"},
    ]

    message_service.get_conversation_history.return_value = [
        {"role": "user", "content": "Halo"}
    ]

    conversation_service.process_message_async = AsyncMock(
        return_value={
            "success": True,
            "response": "Halo juga, ada yang bisa kami bantu?",
        }
    )

    monkeypatch.setattr(
        "app.services.webhook_processor.repository.register_processed_message",
        MagicMock(return_value={
            "id": 50,
            "is_duplicate": False,
            "processing_status": "received",
        }),
    )

    monkeypatch.setattr(
        "app.services.webhook_processor.repository.update_processed_message_status",
        MagicMock(return_value={"id": 50}),
    )

    instance = WebhookProcessor(
        customer_service=customer_service,
        session_service=session_service,
        message_service=message_service,
        conversation_service=conversation_service,
    )

    return {
        "processor": instance,
        "customer": customer_service,
        "session": session_service,
        "message": message_service,
        "conversation": conversation_service,
    }


@pytest.mark.asyncio
async def test_process_incoming_message_success(processor):
    result = await processor["processor"].process_incoming_message({
        "sender": "08123456789",
        "message": "Halo",
        "name": "Rama",
        "id": "MSG001",
    })

    assert result["success"] is True
    assert result["duplicate"] is False
    assert result["customer_id"] == 1
    assert result["session_id"] == 10
    assert result["inbound_message_id"] == 100
    assert result["outbound_message_id"] == 101
    assert result["response"] == (
        "Halo juga, ada yang bisa kami bantu?"
    )

    processor["customer"].get_or_create_customer.assert_called_once()
    processor["session"].get_or_create_session.assert_called_once()
    processor["conversation"].process_message_async.assert_awaited_once()
    processor["session"].update_activity.assert_called_once()


@pytest.mark.asyncio
async def test_process_duplicate_message(processor, monkeypatch):
    monkeypatch.setattr(
        "app.services.webhook_processor.repository.register_processed_message",
        MagicMock(return_value={
            "id": 50,
            "is_duplicate": True,
            "processing_status": "processed",
        }),
    )

    result = await processor["processor"].process_incoming_message({
        "sender": "08123456789",
        "message": "Halo",
        "id": "MSG001",
    })

    assert result["success"] is True
    assert result["duplicate"] is True

    processor["customer"].get_or_create_customer.assert_not_called()
    processor["conversation"].process_message_async.assert_not_called()


@pytest.mark.asyncio
async def test_process_message_invalid_sender(processor):
    with pytest.raises(ValueError, match="Nomor pengirim tidak valid"):
        await processor["processor"].process_incoming_message({
            "sender": "",
            "message": "Halo",
        })


@pytest.mark.asyncio
async def test_process_message_invalid_content(processor):
    with pytest.raises(ValueError, match="Isi pesan tidak valid"):
        await processor["processor"].process_incoming_message({
            "sender": "08123456789",
            "message": "   ",
        })


@pytest.mark.asyncio
async def test_process_message_conversation_error(processor):
    processor["conversation"].process_message_async.side_effect = (
        RuntimeError("Conversation service error")
    )

    with pytest.raises(RuntimeError, match="Conversation service error"):
        await processor["processor"].process_incoming_message({
            "sender": "08123456789",
            "message": "Halo",
            "id": "MSG002",
        })

    processor["message"].update_message_status.assert_called_once_with(
        100,
        "failed",
        error_detail="Conversation service error",
    )
