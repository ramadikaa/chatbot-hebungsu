
import httpx
import pytest

from app.services.fonnte_service import FonnteService


@pytest.mark.asyncio
async def test_send_message_success(monkeypatch):
    service = FonnteService(api_token="test-token")

    async def mock_post(self, url, headers=None, data=None):
        assert url == service.BASE_URL
        assert headers["Authorization"] == "test-token"
        assert data["target"] == "628123456789"
        assert data["message"] == "Halo pelanggan"

        return httpx.Response(
            200,
            json={"status": True, "detail": "success"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    result = await service.send_message(
        "628123456789",
        "Halo pelanggan",
    )

    assert result["success"] is True


@pytest.mark.asyncio
async def test_missing_token():
    service = FonnteService(api_token=None)

    result = await service.send_message(
        "628123456789",
        "Halo",
    )

    assert result["success"] is False
    assert result["error_code"] == "FONNTE_NOT_CONFIGURED"


@pytest.mark.asyncio
async def test_empty_target():
    service = FonnteService(api_token="test-token")

    result = await service.send_message("", "Halo")

    assert result["error_code"] == "INVALID_TARGET"


@pytest.mark.asyncio
async def test_empty_message():
    service = FonnteService(api_token="test-token")

    result = await service.send_message("628123456789", " ")

    assert result["error_code"] == "INVALID_MESSAGE"


@pytest.mark.asyncio
async def test_fonnte_rejected_message(monkeypatch):
    service = FonnteService(api_token="test-token")

    async def mock_post(self, url, headers=None, data=None):
        return httpx.Response(
            200,
            json={"status": False, "reason": "Device disconnected"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    result = await service.send_message("628123456789", "Halo")

    assert result["success"] is False
    assert result["error_code"] == "FONNTE_SEND_FAILED"
