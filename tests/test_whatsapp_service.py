import hashlib
import hmac

import httpx
import pytest

from app.services.whatsapp_service import (
    FonnteProvider,
    WahaProvider,
    format_waha_chat_id,
    get_whatsapp_provider,
    normalize_waha_event,
    verify_waha_hmac,
)


def test_verify_waha_hmac_valid_and_invalid():
    raw_body = b'{"event":"message","payload":{"body":"Halo"}}'
    secret = "rahasia-he-bungsu"
    valid_sig = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha512).hexdigest()

    assert verify_waha_hmac(raw_body, valid_sig, secret) is True
    assert verify_waha_hmac(raw_body, valid_sig.upper(), secret) is True
    assert verify_waha_hmac(raw_body, "bukan-signature", secret) is False
    assert verify_waha_hmac(raw_body, "", secret) is False
    assert verify_waha_hmac(b'{"tampered":true}', valid_sig, secret) is False


def test_format_waha_chat_id():
    assert format_waha_chat_id("6281234567890") == "6281234567890@c.us"
    assert format_waha_chat_id("+62 812-3456-7890") == "6281234567890@c.us"
    assert format_waha_chat_id("6281234567890@c.us") == "6281234567890@c.us"
    assert format_waha_chat_id("12345678901234@lid") == "12345678901234@lid"


def test_normalize_waha_event_standard_message():
    body = {
        "event": "message",
        "session": "default",
        "engine": "NOWEB",
        "payload": {
            "id": "false_6281234567890@c.us_ABC123",
            "timestamp": 1735430000,
            "from": "6281234567890@c.us",
            "chatId": "6281234567890@c.us",
            "body": "  Halo, harga paha berapa?  ",
            "fromMe": False,
            "hasMedia": False,
            "_data": {"pushName": "Budi"},
        },
    }

    result = normalize_waha_event(body)

    assert result["ignored"] is False
    assert result["sender"] == "6281234567890"
    assert result["chat_id"] == "6281234567890@c.us"
    assert result["message"] == "Halo, harga paha berapa?"
    assert result["id"] == "false_6281234567890@c.us_ABC123"
    assert result["timestamp"] == "1735430000"
    assert result["name"] == "Budi"


def test_normalize_waha_event_lid_preserves_chat_id_and_resolves_sender_pn():
    body_with_pn = {
        "event": "message",
        "payload": {
            "id": "msg-lid-1",
            "timestamp": 1735430001,
            "from": "99887766554433@lid",
            "chatId": "99887766554433@lid",
            "body": "PROMO",
            "fromMe": False,
            "_data": {"key": {"senderPn": "628111222333@s.whatsapp.net"}},
        },
    }

    res = normalize_waha_event(body_with_pn)
    assert res["ignored"] is False
    assert res["sender"] == "628111222333"
    assert res["chat_id"] == "99887766554433@lid"

    body_without_pn = {
        "event": "message",
        "payload": {
            "id": "msg-lid-2",
            "timestamp": 1735430002,
            "from": "99887766554433@lid",
            "chatId": "99887766554433@lid",
            "body": "1",
            "fromMe": False,
        },
    }

    res2 = normalize_waha_event(body_without_pn)
    assert res2["ignored"] is False
    assert res2["sender"] == "99887766554433"
    assert res2["chat_id"] == "99887766554433@lid"


@pytest.mark.parametrize(
    "body,expected_reason",
    [
        ({"event": "message.ack", "payload": {"body": "ok"}}, "UNSUPPORTED_EVENT"),
        ({"event": "message", "payload": {"from": "6281234567890@c.us", "body": "hi", "fromMe": True}}, "FROM_ME"),
        ({"event": "message", "payload": {"from": "1203630000@g.us", "body": "hi", "fromMe": False}}, "GROUP_CHAT"),
        ({"event": "message", "payload": {"from": "1203630000@newsletter", "body": "hi", "fromMe": False}}, "NEWSLETTER"),
        ({"event": "message", "payload": {"from": "status@broadcast", "body": "hi", "fromMe": False}}, "STATUS_BROADCAST"),
        ({"event": "message", "payload": {"from": "6281234567890@c.us", "body": "  ", "hasMedia": False, "fromMe": False}}, "EMPTY_BODY"),
    ],
)
def test_normalize_waha_event_ignores_filtered_events(body, expected_reason):
    result = normalize_waha_event(body)
    assert result["ignored"] is True
    assert result["reason"] == expected_reason


def test_normalize_waha_event_accepts_media_only_receipt():
    body = {
        "event": "message",
        "payload": {
            "id": "img-1",
            "timestamp": 1735430010,
            "from": "6281234567890@c.us",
            "chatId": "6281234567890@c.us",
            "body": "",
            "hasMedia": True,
            "media": {
                "url": "http://waha:3000/api/files/default/bukti.jpg",
                "mimetype": "image/jpeg",
                "filename": "bukti.jpg",
            },
            "fromMe": False,
        },
    }

    result = normalize_waha_event(body)
    assert result["ignored"] is False
    assert result["message"] == "[LAMPIRAN MEDIA]"
    assert result["has_media"] is True
    assert result["media"] == {
        "url": "http://waha:3000/api/files/default/bukti.jpg",
        "mimetype": "image/jpeg",
        "filename": "bukti.jpg",
    }


@pytest.mark.asyncio
async def test_waha_provider_send_image_success(monkeypatch):
    provider = WahaProvider(base_url="http://waha:3000", session="default", api_key="test-key")

    async def mock_post(self, url, headers=None, json=None):
        assert url == "http://waha:3000/api/sendImage"
        assert headers["X-Api-Key"] == "test-key"
        assert json == {
            "session": "default",
            "chatId": "628111000999@c.us",
            "file": {
                "mimetype": "image/jpeg",
                "url": "http://waha:3000/api/files/default/bukti.jpg",
                "filename": "bukti.jpg",
            },
            "caption": "Bukti transfer ORD-123",
        }
        return httpx.Response(201, json={"id": "img-sent-1"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    res = await provider.send_image(
        target="628111000999",
        media_url="http://waha:3000/api/files/default/bukti.jpg",
        mimetype="image/jpeg",
        filename="bukti.jpg",
        caption="Bukti transfer ORD-123",
    )
    assert res["success"] is True


def test_get_whatsapp_provider_factory():
    assert isinstance(get_whatsapp_provider("waha"), WahaProvider)
    assert isinstance(get_whatsapp_provider("fonnte"), FonnteProvider)
    with pytest.raises(ValueError):
        get_whatsapp_provider("unknown")


def test_waha_provider_is_configured_flag():
    assert WahaProvider(base_url="http://waha:3000", api_key="secret").is_configured is True
    assert WahaProvider(base_url="http://waha:3000", api_key="").is_configured is False


@pytest.mark.asyncio
async def test_waha_provider_send_message_success(monkeypatch):
    provider = WahaProvider(
        base_url="http://waha:3000/",
        session="default",
        api_key="test-key",
    )

    async def mock_post(self, url, headers=None, json=None):
        assert url == "http://waha:3000/api/sendText"
        assert headers["X-Api-Key"] == "test-key"
        assert json == {
            "session": "default",
            "chatId": "99887766554433@lid",
            "text": "Halo kak!",
        }
        return httpx.Response(201, json={"id": "sent-1"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    result = await provider.send_message(
        target="628111222333",
        message="  Halo kak!  ",
        chat_id="99887766554433@lid",
    )
    assert result["success"] is True


@pytest.mark.asyncio
async def test_waha_provider_missing_api_key():
    provider = WahaProvider(base_url="http://waha:3000", api_key=None)
    result = await provider.send_message("6281234567890", "Halo")
    assert result["success"] is False
    assert result["error_code"] == "WAHA_NOT_CONFIGURED"


@pytest.mark.asyncio
async def test_waha_provider_typing_endpoints(monkeypatch):
    provider = WahaProvider(base_url="http://waha:3000", session="default", api_key="k")
    called = []

    async def mock_post(self, url, headers=None, json=None):
        called.append((url, json))
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    assert await provider.start_typing("6281234567890") is True
    assert await provider.stop_typing("6281234567890") is True
    assert called[0] == (
        "http://waha:3000/api/startTyping",
        {"session": "default", "chatId": "6281234567890@c.us"},
    )
    assert called[1] == (
        "http://waha:3000/api/stopTyping",
        {"session": "default", "chatId": "6281234567890@c.us"},
    )
