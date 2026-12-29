
import pytest

from app.services.message_service import MessageService


@pytest.fixture
def service():
    return MessageService()


def test_save_message(service, monkeypatch):
    expected = {
        "id": 1,
        "content": "Halo",
        "sender_type": "customer",
    }

    monkeypatch.setattr(
        "app.services.message_service.repository.create_message",
        lambda **kwargs: expected,
    )

    result = service.save_message(content="Halo")

    assert result == expected


def test_save_message_empty(service):
    with pytest.raises(ValueError):
        service.save_message(content=" ")


def test_get_message(service, monkeypatch):
    expected = {"id": 1, "content": "Halo"}

    monkeypatch.setattr(
        "app.services.message_service.repository.get_message_by_id",
        lambda message_id: expected,
    )

    assert service.get_message(1) == expected


def test_get_customer_messages(service, monkeypatch):
    expected = [
        {"id": 2, "content": "Pesan kedua"},
        {"id": 1, "content": "Pesan pertama"},
    ]

    monkeypatch.setattr(
        "app.services.message_service.repository.get_messages_by_customer",
        lambda **kwargs: expected,
    )

    result = service.get_customer_messages(1)

    assert result == list(reversed(expected))


def test_get_customer_messages_invalid_limit(service):
    with pytest.raises(ValueError):
        service.get_customer_messages(1, limit=0)


def test_get_session_messages(service, monkeypatch):
    monkeypatch.setattr(
        "app.services.message_service.repository.get_session_by_id",
        lambda session_id: {"id": 10, "customer_id": 1},
    )

    monkeypatch.setattr(
        "app.services.message_service.repository.get_messages_by_session",
        lambda **kwargs: [
            {"id": 3, "session_id": 10},
            {"id": 1, "session_id": 10},
        ],
    )

    result = service.get_session_messages(10)

    assert [item["id"] for item in result] == [1, 3]

def test_get_session_messages_missing_session(service, monkeypatch):
    monkeypatch.setattr(
        "app.services.message_service.repository.get_session_by_id",
        lambda session_id: None,
    )

    with pytest.raises(ValueError):
        service.get_session_messages(10)


def test_conversation_history(service, monkeypatch):
    messages = [
        {
            "id": 4,
            "sender_type": "bot",
            "direction": "outbound",
            "message_type": "text",
            "content": "Halo, ada yang bisa dibantu?",
            "session_id": 1,
            "status": "sent",
        },
        {
            "id": 3,
            "sender_type": "customer",
            "direction": "inbound",
            "message_type": "text",
            "content": "Ada paket Bandung?",
            "session_id": 1,
            "status": "received",
        },
        {
            "id": 2,
            "sender_type": "system",
            "direction": "internal",
            "message_type": "notification",
            "content": "Notifikasi sistem",
            "session_id": 1,
            "status": "processed",
        },
        {
            "id": 1,
            "sender_type": "admin",
            "direction": "outbound",
            "message_type": "text",
            "content": "Silakan hubungi admin.",
            "session_id": 1,
            "status": "sent",
        },
    ]

    monkeypatch.setattr(
        "app.services.message_service.repository.get_messages_by_customer",
        lambda **kwargs: messages,
    )

    result = service.get_conversation_history(1)

    assert result == [
        {"role": "assistant", "content": "Silakan hubungi admin."},
        {"role": "user", "content": "Ada paket Bandung?"},
        {"role": "assistant", "content": "Halo, ada yang bisa dibantu?"},
    ]

def test_conversation_history_session_filter(service, monkeypatch):
    monkeypatch.setattr(
        "app.services.message_service.repository.get_session_by_id",
        lambda session_id: {
            "id": 1,
            "customer_id": 1,
        },
    )

    monkeypatch.setattr(
        "app.services.message_service.repository.get_messages_by_session",
        lambda **kwargs: [
            {
                "sender_type": "customer",
                "direction": "inbound",
                "message_type": "text",
                "content": "Pesan sesi ini",
                "session_id": 1,
                "status": "received",
            },
        ],
    )

    result = service.get_conversation_history(
        customer_id=1,
        session_id=1,
    )

    assert result == [
        {"role": "user", "content": "Pesan sesi ini"}
    ]

def test_conversation_history_invalid_limit(service):
    with pytest.raises(ValueError):
        service.get_conversation_history(1, limit=0)


def test_update_message_status(service, monkeypatch):
    expected = {"id": 1, "status": "sent"}

    monkeypatch.setattr(
        "app.services.message_service.repository.update_message_status",
        lambda **kwargs: expected,
    )

    result = service.update_message_status(1, "sent")

    assert result == expected
