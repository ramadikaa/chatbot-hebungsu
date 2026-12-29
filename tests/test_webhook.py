
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_fonnte_webhook_success(monkeypatch):
    async def mock_process(payload):
        return {
            "success": True,
            "duplicate": False,
            "customer_id": 1,
            "session_id": 1,
            "inbound_message_id": 1,
            "outbound_message_id": 2,
            "response": "Halo! Selamat datang.",
            "message": "Pesan berhasil diproses.",
        }

    monkeypatch.setattr(
        "app.api.webhook.webhook_processor.process_incoming_message",
        mock_process,
    )

    client = TestClient(app)

    response = client.post(
        "/webhook/fonnte",
        json={
            "sender": "628123456789",
            "message": "MENU",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["success"] is True
    assert data["duplicate"] is False
    assert data["customer_id"] == 1
    assert data["session_id"] == 1
    assert data["response"] == "Halo! Selamat datang."



def test_fonnte_webhook_missing_sender():
    response = client.post(
        "/webhook/fonnte",
        json={
            "message": "Halo",
        },
    )

    assert response.status_code == 422


def test_fonnte_webhook_missing_message():
    response = client.post(
        "/webhook/fonnte",
        json={
            "sender": "628123456789",
        },
    )

    assert response.status_code == 422


def test_fonnte_webhook_empty_payload():
    response = client.post(
        "/webhook/fonnte",
        json={},
    )

    assert response.status_code == 422


def test_fonnte_webhook_invalid_sender_type():
    response = client.post(
        "/webhook/fonnte",
        json={
            "sender": 123456789,
            "message": "Halo",
        },
    )

    assert response.status_code == 422
