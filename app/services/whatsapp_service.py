import hashlib
import hmac
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.fonnte_service import FonnteService

logger = get_logger("whatsapp")


def verify_waha_hmac(raw_body: bytes, signature: str, secret: str) -> bool:
    """Memverifikasi header X-Webhook-Hmac (HMAC-SHA512 hex) dari WAHA."""
    if not secret or not signature:
        return False

    expected = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha512,
    ).hexdigest()

    return hmac.compare_digest(expected, signature.strip().lower())


def format_waha_chat_id(target: str) -> str:
    """Memastikan target memakai format chatId WAHA (`@c.us`, `@lid`, dll.)."""
    cleaned = (target or "").strip()
    if not cleaned:
        return ""

    if "@" in cleaned:
        return cleaned

    digits = re.sub(r"\D", "", cleaned)
    return f"{digits}@c.us" if digits else ""


def _resolve_sender_digits(payload: dict[str, Any], raw_chat_id: str) -> str:
    """Mengambil digit nomor telepon dari `@c.us` atau fallback aman untuk `@lid`."""
    raw_data = payload.get("_data") if isinstance(payload.get("_data"), dict) else {}
    key_data = raw_data.get("key") if isinstance(raw_data.get("key"), dict) else {}

    if raw_chat_id.endswith("@lid"):
        for candidate in (
            payload.get("senderPn"),
            key_data.get("senderPn"),
            key_data.get("remoteJidAlt"),
            raw_data.get("senderPn"),
        ):
            if isinstance(candidate, str) and candidate.strip():
                digits = re.sub(r"\D", "", candidate.split("@")[0])
                if 8 <= len(digits) <= 20:
                    return digits

    local_part = raw_chat_id.split("@")[0]
    return re.sub(r"\D", "", local_part)


def normalize_waha_event(body: dict[str, Any]) -> dict[str, Any]:
    """Menyaring & menormalisasi payload webhook WAHA menjadi format internal."""
    if not isinstance(body, dict):
        return {"ignored": True, "reason": "INVALID_PAYLOAD"}

    if body.get("event") != "message":
        return {"ignored": True, "reason": "UNSUPPORTED_EVENT"}

    payload = body.get("payload")
    if not isinstance(payload, dict):
        return {"ignored": True, "reason": "MISSING_PAYLOAD"}

    if payload.get("fromMe") is True:
        return {"ignored": True, "reason": "FROM_ME"}

    raw_chat_id = str(payload.get("chatId") or payload.get("from") or "").strip()
    if not raw_chat_id:
        return {"ignored": True, "reason": "MISSING_SENDER"}

    if raw_chat_id == "status@broadcast":
        return {"ignored": True, "reason": "STATUS_BROADCAST"}
    if raw_chat_id.endswith("@g.us"):
        return {"ignored": True, "reason": "GROUP_CHAT"}
    if raw_chat_id.endswith("@newsletter"):
        return {"ignored": True, "reason": "NEWSLETTER"}

    text = payload.get("body")
    has_text = isinstance(text, str) and bool(text.strip())
    raw_media = payload.get("media") if isinstance(payload.get("media"), dict) else None
    has_media = bool(payload.get("hasMedia") is True or raw_media is not None)

    if not has_text and not has_media:
        return {"ignored": True, "reason": "EMPTY_BODY"}

    sender = _resolve_sender_digits(payload, raw_chat_id)
    if not sender:
        return {"ignored": True, "reason": "INVALID_SENDER"}

    media_info = None
    if raw_media and raw_media.get("url"):
        media_info = {
            "url": str(raw_media["url"]).strip(),
            "mimetype": str(raw_media.get("mimetype") or "application/octet-stream").strip(),
            "filename": str(raw_media.get("filename") or "lampiran").strip(),
        }

    raw_data = payload.get("_data") if isinstance(payload.get("_data"), dict) else {}
    push_name = raw_data.get("pushName") or payload.get("pushName")
    timestamp = payload.get("timestamp")

    return {
        "ignored": False,
        "sender": sender,
        "chat_id": raw_chat_id,
        "message": text.strip() if has_text else "[LAMPIRAN MEDIA]",
        "has_media": has_media,
        "media": media_info,
        "id": str(payload["id"]) if payload.get("id") is not None else None,
        "timestamp": str(timestamp) if timestamp is not None else None,
        "name": push_name.strip() if isinstance(push_name, str) and push_name.strip() else None,
    }


class WhatsAppProvider(ABC):
    """Interface pengirim pesan WhatsApp agar gateway mudah diganti."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def send_message(
        self,
        target: str,
        message: str,
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    async def send_image(
        self,
        target: str,
        media_url: str,
        mimetype: str = "image/jpeg",
        filename: str = "bukti.jpg",
        caption: str = "",
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        return {
            "success": False,
            "error_code": "MEDIA_NOT_SUPPORTED",
            "message": "Provider tidak mendukung pengiriman gambar langsung.",
        }

    async def start_typing(self, chat_id: str) -> bool:
        return False

    async def stop_typing(self, chat_id: str) -> bool:
        return False


class WahaProvider(WhatsAppProvider):
    """Adapter resmi WAHA (engine NOWEB): sendText, startTyping, stopTyping."""

    def __init__(
        self,
        base_url: str | None = None,
        session: str | None = None,
        api_key: str | None = None,
        timeout: float = 15.0,
    ):
        resolved_url = base_url if base_url is not None else settings.waha_base_url
        self.base_url = (resolved_url or "").rstrip("/")
        self.session = (session if session is not None else settings.waha_session) or "default"
        self.api_key = self._resolve_secret(api_key, settings.waha_api_key)
        self.timeout = timeout

    @staticmethod
    def _resolve_secret(explicit: str | None, fallback: Any) -> str | None:
        if explicit is not None:
            return explicit.strip() or None
        if not fallback:
            return None
        if hasattr(fallback, "get_secret_value"):
            return fallback.get_secret_value() or None
        return str(fallback).strip() or None

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def _headers(self) -> dict[str, str]:
        return {"X-Api-Key": self.api_key or "", "Content-Type": "application/json"}

    async def send_message(
        self,
        target: str,
        message: str,
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured:
            return {
                "success": False,
                "error_code": "WAHA_NOT_CONFIGURED",
                "message": "WAHA base URL atau API key belum dikonfigurasi.",
            }

        resolved_chat_id = format_waha_chat_id(chat_id or target)
        if not resolved_chat_id:
            return {
                "success": False,
                "error_code": "INVALID_TARGET",
                "message": "Nomor/chatId tujuan tidak boleh kosong.",
            }

        if not isinstance(message, str) or not message.strip():
            return {
                "success": False,
                "error_code": "INVALID_MESSAGE",
                "message": "Pesan tidak boleh kosong.",
            }

        url = f"{self.base_url}/api/sendText"
        payload = {
            "session": self.session,
            "chatId": resolved_chat_id,
            "text": message.strip(),
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=self._headers(), json=payload)
                response.raise_for_status()
                data = response.json() if response.content else {}

            logger.info("Pesan WAHA terkirim ke chat_id=%s", resolved_chat_id)
            return {"success": True, "data": data}
        except httpx.TimeoutException:
            return {"success": False, "error_code": "WAHA_TIMEOUT", "message": "Permintaan ke WAHA mengalami timeout."}
        except httpx.HTTPStatusError as exc:
            return {
                "success": False,
                "error_code": "WAHA_HTTP_ERROR",
                "message": f"WAHA mengembalikan HTTP {exc.response.status_code}.",
            }
        except httpx.RequestError:
            return {"success": False, "error_code": "WAHA_CONNECTION_ERROR", "message": "Tidak dapat terhubung ke WAHA."}
        except ValueError:
            return {"success": False, "error_code": "WAHA_INVALID_JSON", "message": "Respons WAHA bukan JSON yang valid."}

    async def send_image(
        self,
        target: str,
        media_url: str,
        mimetype: str = "image/jpeg",
        filename: str = "bukti.jpg",
        caption: str = "",
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured:
            return {
                "success": False,
                "error_code": "WAHA_NOT_CONFIGURED",
                "message": "WAHA base URL atau API key belum dikonfigurasi.",
            }

        resolved_chat_id = format_waha_chat_id(chat_id or target)
        if not resolved_chat_id or not media_url:
            return {
                "success": False,
                "error_code": "INVALID_MEDIA_PAYLOAD",
                "message": "Tujuan atau URL media tidak valid.",
            }

        url = f"{self.base_url}/api/sendImage"
        payload = {
            "session": self.session,
            "chatId": resolved_chat_id,
            "file": {
                "mimetype": mimetype or "image/jpeg",
                "url": media_url,
                "filename": filename or "bukti.jpg",
            },
            "caption": caption or "",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=self._headers(), json=payload)
                response.raise_for_status()
                data = response.json() if response.content else {}
            logger.info("Gambar WAHA terkirim ke chat_id=%s", resolved_chat_id)
            return {"success": True, "data": data}
        except httpx.TimeoutException:
            return {"success": False, "error_code": "WAHA_TIMEOUT", "message": "Timeout kirim gambar ke WAHA."}
        except httpx.HTTPStatusError as exc:
            return {
                "success": False,
                "error_code": "WAHA_HTTP_ERROR",
                "message": f"WAHA mengembalikan HTTP {exc.response.status_code}.",
            }
        except httpx.RequestError:
            return {"success": False, "error_code": "WAHA_CONNECTION_ERROR", "message": "Gagal terhubung ke WAHA."}
        except ValueError:
            return {"success": False, "error_code": "WAHA_INVALID_JSON", "message": "Respons WAHA bukan JSON."}

    async def _post_typing(self, endpoint: str, chat_id: str) -> bool:
        if not self.is_configured:
            return False
        resolved_chat_id = format_waha_chat_id(chat_id)
        if not resolved_chat_id:
            return False
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.post(
                    f"{self.base_url}{endpoint}",
                    headers=self._headers(),
                    json={"session": self.session, "chatId": resolved_chat_id},
                )
                response.raise_for_status()
            return True
        except Exception:
            return False

    async def start_typing(self, chat_id: str) -> bool:
        return await self._post_typing("/api/startTyping", chat_id)

    async def stop_typing(self, chat_id: str) -> bool:
        return await self._post_typing("/api/stopTyping", chat_id)


class FonnteProvider(WhatsAppProvider):
    """Adapter cadangan untuk FonnteService eksisting."""

    def __init__(self, service: FonnteService | None = None):
        self.service = service or FonnteService()

    @property
    def is_configured(self) -> bool:
        return bool(self.service.api_token)

    async def send_message(
        self,
        target: str,
        message: str,
        chat_id: str | None = None,
    ) -> dict[str, Any]:
        return await self.service.send_message(target=target, message=message)


def get_whatsapp_provider(provider_name: str | None = None) -> WhatsAppProvider:
    """Memilih provider WhatsApp berdasarkan parameter atau settings."""
    selected = (provider_name or settings.whatsapp_provider).strip().lower()
    if selected == "waha":
        return WahaProvider()
    if selected == "fonnte":
        return FonnteProvider()
    raise ValueError(f"WhatsApp provider tidak dikenal: {selected}")
