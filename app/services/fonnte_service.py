
import httpx
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("fonnte")


class FonnteService:
    BASE_URL = "https://api.fonnte.com/send"

    def __init__(
        self,
        api_token: str | None = None,
        timeout: float = 15.0,
    ):
        self.api_token = api_token or self._get_api_token()
        self.timeout = timeout

    @staticmethod
    def _get_api_token() -> str | None:
        token = settings.fonnte_api_token

        if not token:
            return None

        if hasattr(token, "get_secret_value"):
            return token.get_secret_value()

        return str(token)

    async def send_message(
        self,
        target: str,
        message: str,
    ) -> dict[str, Any]:
        if not self.api_token:
            return {
                "success": False,
                "error_code": "FONNTE_NOT_CONFIGURED",
                "message": "Fonnte API token belum dikonfigurasi.",
            }

        if not target or not target.strip():
            return {
                "success": False,
                "error_code": "INVALID_TARGET",
                "message": "Nomor tujuan tidak boleh kosong.",
            }

        if not message or not message.strip():
            return {
                "success": False,
                "error_code": "INVALID_MESSAGE",
                "message": "Pesan tidak boleh kosong.",
            }

        headers = {
            "Authorization": self.api_token,
        }

        payload = {
            "target": target.strip(),
            "message": message.strip(),
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:
                response = await client.post(
                    self.BASE_URL,
                    headers=headers,
                    data=payload,
                )

                response.raise_for_status()
                result = response.json()

                if not isinstance(result, dict):
                    return {
                        "success": False,
                        "error_code": "INVALID_RESPONSE",
                        "message": "Respons Fonnte tidak valid.",
                    }

                if result.get("status") is True:
                    logger.info("Pesan Fonnte terkirim ke target=%s", target.strip())
                    return {
                        "success": True,
                        "data": result,
                    }

                logger.warning(
                    "Fonnte gagal kirim ke target=%s reason=%s",
                    target.strip(),
                    result.get("reason"),
                )

                return {
                    "success": False,
                    "error_code": "FONNTE_SEND_FAILED",
                    "message": result.get(
                        "reason",
                        "Pesan gagal dikirim melalui Fonnte.",
                    ),
                    "data": result,
                }

        except httpx.TimeoutException:
            return {
                "success": False,
                "error_code": "FONNTE_TIMEOUT",
                "message": "Permintaan ke Fonnte mengalami timeout.",
            }

        except httpx.HTTPStatusError as exc:
            return {
                "success": False,
                "error_code": "FONNTE_HTTP_ERROR",
                "message": f"Fonnte mengembalikan HTTP {exc.response.status_code}.",
            }

        except httpx.RequestError:
            return {
                "success": False,
                "error_code": "FONNTE_CONNECTION_ERROR",
                "message": "Tidak dapat terhubung ke Fonnte.",
            }

        except ValueError:
            return {
                "success": False,
                "error_code": "FONNTE_INVALID_JSON",
                "message": "Respons Fonnte bukan JSON yang valid.",
            }


fonnte_service = FonnteService()
