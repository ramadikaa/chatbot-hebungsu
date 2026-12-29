
import hmac
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.core.config import settings
from app.services.dependencies import webhook_processor
from app.services.whatsapp_service import normalize_waha_event, verify_waha_hmac


router = APIRouter(
    prefix="/webhook",
    tags=["Webhook"],
)


class FonnteWebhookPayload(BaseModel):
    sender: str
    message: str

    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "example": {
                "sender": "628123456789",
                "message": "Halo, saya ingin melihat paket wisata",
            }
        },
    )


@router.post("/fonnte")
async def fonnte_webhook(
    payload: FonnteWebhookPayload,
    request: Request,
) -> dict[str, Any]:
    """
    Menerima dan memproses pesan masuk dari Fonnte.

    Jika FONNTE_WEBHOOK_SECRET diset, request wajib menyertakan
    secret yang sama melalui query `?secret=...` atau header
    `X-Webhook-Secret`.
    """

    configured_secret = settings.fonnte_webhook_secret

    if configured_secret:
        provided = (
            request.query_params.get("secret")
            or request.headers.get("x-webhook-secret")
            or ""
        )
        if not hmac.compare_digest(
            provided, configured_secret.get_secret_value()
        ):
            raise HTTPException(
                status_code=403,
                detail="Webhook tidak diizinkan.",
            )

    try:
        result = await webhook_processor.process_incoming_message(
            payload.model_dump()
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Terjadi kesalahan saat memproses pesan.",
        ) from error


@router.post("/waha")
async def waha_webhook(request: Request) -> dict[str, Any]:
    """
    Menerima dan memproses pesan masuk dari WAHA (engine NOWEB).

    Jika WAHA_WEBHOOK_HMAC_KEY diset, request wajib menyertakan
    header `X-Webhook-Hmac` (HMAC-SHA512 hex atas raw request body).
    """
    raw_body = await request.body()
    hmac_key = settings.waha_webhook_hmac_key

    if hmac_key:
        signature = request.headers.get("x-webhook-hmac") or ""
        if not verify_waha_hmac(raw_body, signature, hmac_key.get_secret_value()):
            raise HTTPException(
                status_code=403,
                detail="Signature webhook WAHA tidak valid.",
            )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise HTTPException(
            status_code=400,
            detail="Payload JSON WAHA tidak valid.",
        ) from error

    normalized = normalize_waha_event(payload)
    if normalized["ignored"]:
        return {
            "success": True,
            "ignored": True,
            "reason": normalized["reason"],
        }

    try:
        return await webhook_processor.process_incoming_message(normalized)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Terjadi kesalahan saat memproses pesan.",
        ) from error
