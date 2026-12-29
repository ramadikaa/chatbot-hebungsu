import hashlib
import hmac
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.config import settings
from app.database import repository
from app.database.connection import get_connection
from app.services.dependencies import order_service, product_service, promo_service
from app.services.product_service import format_timestamp_id

router = APIRouter(prefix="/admin", tags=["Admin UI"])

TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "templates" / "admin_dashboard.html"
SESSION_COOKIE = "he_bungsu_admin"
SESSION_TTL_SECONDS = 7 * 24 * 3600


def _get_configured_password() -> str | None:
    secret = settings.admin_dashboard_password
    if not secret:
        return None
    val = secret.get_secret_value() if hasattr(secret, "get_secret_value") else str(secret)
    return val if val.strip() else None


def _get_signing_key() -> bytes | None:
    session_secret = settings.admin_session_secret
    if session_secret:
        val = (
            session_secret.get_secret_value()
            if hasattr(session_secret, "get_secret_value")
            else str(session_secret)
        )
        if val.strip():
            return val.encode("utf-8")
    pwd = _get_configured_password()
    if not pwd:
        return None
    return hashlib.sha256(f"he-bungsu-ui:{pwd}".encode("utf-8")).digest()


def create_session_token(now_ts: int | None = None) -> str:
    key = _get_signing_key()
    if not key:
        raise RuntimeError("ADMIN_DASHBOARD_PASSWORD belum dikonfigurasi.")
    expires_at = int(time.time() if now_ts is None else now_ts) + SESSION_TTL_SECONDS
    payload = f"admin.{expires_at}"
    sig = hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session_token(token: str | None, now_ts: int | None = None) -> bool:
    if not token:
        return False
    key = _get_signing_key()
    if not key:
        return False
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "admin":
        return False
    try:
        expires_at = int(parts[1])
    except ValueError:
        return False
    current = int(time.time() if now_ts is None else now_ts)
    if current > expires_at:
        return False
    payload = f"{parts[0]}.{parts[1]}"
    expected = hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts[2])


def verify_admin_password(candidate: str) -> bool:
    configured = _get_configured_password()
    if not configured or not isinstance(candidate, str):
        return False
    return hmac.compare_digest(configured, candidate)


def require_admin_auth(request: Request) -> None:
    if not _get_configured_password():
        raise HTTPException(
            status_code=503,
            detail="ADMIN_DASHBOARD_PASSWORD belum diset di app/.env.",
        )
    token = request.cookies.get(SESSION_COOKIE)
    if not verify_session_token(token):
        raise HTTPException(status_code=401, detail="Silakan login terlebih dahulu.")


def _fetch_orders(scope: str = "all") -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        where = ""
        if scope == "active":
            where = "WHERE o.status IN ('waiting_confirmation', 'confirmed')"
        elif scope == "closed":
            where = "WHERE o.status IN ('completed', 'cancelled')"
        rows = conn.execute(
            f"""
            SELECT o.*, c.phone_number, c.display_name, t.ticket_code, t.status AS ticket_status
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            LEFT JOIN admin_tickets t ON t.id = o.ticket_id
            {where}
            ORDER BY o.id DESC
            LIMIT 100
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _fetch_standalone_active_tickets() -> list[dict[str, Any]]:
    repository.auto_close_stale_tickets(settings.ticket_auto_close_hours)
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT t.*, c.phone_number, c.display_name
            FROM admin_tickets t
            JOIN customers c ON c.id = t.customer_id
            WHERE t.status IN ('waiting_admin', 'in_progress')
              AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.ticket_id = t.id)
            ORDER BY t.id DESC
            LIMIT 50
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def build_overview_payload(scope: str = "active") -> dict[str, Any]:
    products = product_service.list_products(active_only=False)
    for p in products:
        p["updated_at_label"] = format_timestamp_id(p.get("updated_at"))

    orders = _fetch_orders(scope)
    all_active_orders = _fetch_orders("active")
    standalone_tickets = _fetch_standalone_active_tickets()
    active_promo = promo_service.get_active_promo()
    if active_promo:
        active_promo["updated_at_label"] = format_timestamp_id(active_promo.get("updated_at"))

    waiting_count = sum(1 for o in all_active_orders if o["status"] == "waiting_confirmation")
    low_or_out_count = sum(
        1 for p in products if p.get("is_active") and p.get("stock_status") in ("low", "out_of_stock")
    )

    return {
        "summary": {
            "waiting_orders": waiting_count,
            "active_orders": len(all_active_orders),
            "active_tickets": len(standalone_tickets),
            "low_or_out_products": low_or_out_count,
            "total_products": len(products),
            "has_promo": active_promo is not None,
        },
        "last_catalog_update": format_timestamp_id(product_service.get_last_updated_at()),
        "products": products,
        "orders": orders,
        "standalone_tickets": standalone_tickets,
        "promo": active_promo,
    }


class LoginPayload(BaseModel):
    password: str


class BulkProductItem(BaseModel):
    code: str
    price_per_kg: int
    stock_status: str
    is_active: bool = True


class BulkProductsPayload(BaseModel):
    items: list[BulkProductItem]


class CreateProductPayload(BaseModel):
    code: str
    name: str
    price_per_kg: int
    min_order_kg: float = 0.5
    category: str = "daging"
    stock_status: str = "available"
    cooking_notes: str | None = None
    b2b_note: str | None = None


class UpdateOrderStatusPayload(BaseModel):
    status: str


class PromoPayload(BaseModel):
    content: str


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def admin_page() -> HTMLResponse:
    if not TEMPLATE_PATH.exists():
        raise HTTPException(status_code=500, detail="Template Admin UI tidak ditemukan.")
    return HTMLResponse(TEMPLATE_PATH.read_text(encoding="utf-8"))


@router.get("/api/session")
async def session_status(request: Request) -> dict[str, Any]:
    configured = _get_configured_password() is not None
    authenticated = configured and verify_session_token(request.cookies.get(SESSION_COOKIE))
    return {"configured": configured, "authenticated": authenticated}


@router.post("/api/login")
async def login(payload: LoginPayload, response: Response) -> dict[str, Any]:
    if not _get_configured_password():
        raise HTTPException(
            status_code=503,
            detail="ADMIN_DASHBOARD_PASSWORD belum diset di app/.env.",
        )
    if not verify_admin_password(payload.password):
        raise HTTPException(status_code=401, detail="Password admin salah.")

    token = create_session_token()
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
    )
    return {"success": True}


@router.post("/api/logout")
async def logout(response: Response) -> dict[str, Any]:
    response.delete_cookie(key=SESSION_COOKIE)
    return {"success": True}


@router.get("/api/overview")
async def get_overview(request: Request, scope: str = "active") -> dict[str, Any]:
    require_admin_auth(request)
    if scope not in ("active", "all", "closed"):
        scope = "active"
    return build_overview_payload(scope=scope)


@router.post("/api/products/bulk")
async def bulk_update_products(request: Request, payload: BulkProductsPayload) -> dict[str, Any]:
    require_admin_auth(request)
    updated = 0
    errors: list[str] = []

    for item in payload.items:
        try:
            existing = product_service.get_product_by_code(item.code)
            if not existing:
                errors.append(f"Kode {item.code} tidak ditemukan.")
                continue
            product_service.update_price(item.code, item.price_per_kg, updated_by="admin-ui")
            product_service.update_stock_status(item.code, item.stock_status, updated_by="admin-ui")
            if bool(existing["is_active"]) != bool(item.is_active):
                product_service.set_product_active(item.code, item.is_active, updated_by="admin-ui")
            updated += 1
        except ValueError as err:
            errors.append(f"{item.code}: {err}")

    return {"success": updated > 0 or not errors, "updated": updated, "errors": errors}


@router.post("/api/products")
async def create_product(request: Request, payload: CreateProductPayload) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        product = product_service.create_product(
            code=payload.code,
            name=payload.name,
            price_per_kg=payload.price_per_kg,
            min_order_kg=payload.min_order_kg,
            category=payload.category,
            stock_status=payload.stock_status,
            cooking_notes=payload.cooking_notes,
            b2b_note=payload.b2b_note,
            updated_by="admin-ui",
        )
        return {"success": True, "product": product}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/api/orders/{order_code}/status")
async def update_order_status(
    request: Request,
    order_code: str,
    payload: UpdateOrderStatusPayload,
) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        order = order_service.update_order_status(order_code, payload.status)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_code} tidak ditemukan.")

    # Jika order selesai atau batal, tutup tiket agar bot otomatis aktif lagi.
    if payload.status in ("completed", "cancelled") and order.get("ticket_id"):
        repository.update_ticket_status(order["ticket_id"], status="closed")

    return {"success": True, "order": order}


@router.post("/api/tickets/{ticket_code}/close")
async def close_ticket(request: Request, ticket_code: str) -> dict[str, Any]:
    require_admin_auth(request)
    ticket = repository.get_ticket_by_code(ticket_code.strip().upper())
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Tiket {ticket_code} tidak ditemukan.")
    updated = repository.update_ticket_status(ticket["id"], status="closed")
    return {"success": True, "ticket": updated}


@router.post("/api/promo")
async def save_promo(request: Request, payload: PromoPayload) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        promo = promo_service.set_promo(payload.content, updated_by="admin-ui")
        return {"success": True, "promo": promo}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.delete("/api/promo")
async def delete_promo(request: Request) -> dict[str, Any]:
    require_admin_auth(request)
    cleared = promo_service.clear_promo()
    return {"success": True, "cleared": cleared}
