import csv
import hashlib
import hmac
import io
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.config import settings
from app.database import repository
from app.database.connection import (
    get_connection,
    migrate_orders_payment_columns,
    migrate_promos_quota_columns,
    migrate_store_status_table,
)
from app.services.dependencies import (
    knowledge_service,
    message_service,
    order_service,
    product_service,
    promo_service,
    store_status_service,
    whatsapp_provider,
)
from app.services.order_service import FULFILLMENT_LABELS, SCHEDULE_LABELS
from app.services.product_service import MONTHS_ID, format_timestamp_id

router = APIRouter(prefix="/admin", tags=["Admin UI"])
migrate_orders_payment_columns()
migrate_promos_quota_columns()
migrate_store_status_table()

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


def _parse_order_dt_wib(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text.replace(" ", "T"))
    except ValueError:
        return None
    tz_wib = ZoneInfo(settings.timezone)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz_wib)


def _format_order_ts_wib(raw: str | None) -> str:
    dt = _parse_order_dt_wib(raw)
    if not dt:
        return "-"
    return f"{dt.day} {MONTHS_ID[dt.month]} {dt.year}, {dt.strftime('%H:%M')}"


def _fetch_orders(scope: str = "all", limit: int = 100) -> list[dict[str, Any]]:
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
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["created_at_label"] = _format_order_ts_wib(item.get("created_at"))
            item["closed_at_label"] = _format_order_ts_wib(item.get("closed_at"))
            result.append(item)
        return result
    finally:
        conn.close()


def _compute_sales_summary(
    orders: list[dict[str, Any]],
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    tz_wib = ZoneInfo(settings.timezone)
    current = (now_dt or datetime.now(tz_wib)).astimezone(tz_wib)
    today_date = current.date()
    month_key = (today_date.year, today_date.month)

    daily_map: dict[str, dict[str, Any]] = {}
    for offset in range(6, -1, -1):
        d = today_date - timedelta(days=offset)
        key = d.isoformat()
        daily_map[key] = {
            "date": key,
            "label": f"{d.day} {MONTHS_ID[d.month]}",
            "completed_count": 0,
            "revenue_est": 0,
        }

    today_completed_count = 0
    today_revenue_est = 0
    month_completed_count = 0
    month_revenue_est = 0
    total_completed_count = 0
    total_revenue_est = 0
    total_cancelled_count = 0
    unpriced_completed_count = 0
    finalized_count = 0
    paid_count = 0
    cod_count = 0

    for o in orders:
        status = o.get("status")
        if status == "cancelled":
            total_cancelled_count += 1
            continue
        if status != "completed":
            continue

        total_completed_count += 1
        final_total = o.get("final_total")
        est = o.get("estimated_total")
        if final_total is not None:
            amount = int(final_total)
            finalized_count += 1
        elif est is not None:
            amount = int(est)
        else:
            amount = 0
            unpriced_completed_count += 1

        pay_status = o.get("payment_status")
        if pay_status == "paid":
            paid_count += 1
        elif pay_status == "cod":
            cod_count += 1

        total_revenue_est += amount

        ref_dt = _parse_order_dt_wib(o.get("closed_at") or o.get("updated_at") or o.get("created_at"))
        if not ref_dt:
            continue
        ref_date = ref_dt.date()
        if ref_date == today_date:
            today_completed_count += 1
            today_revenue_est += amount
        if (ref_date.year, ref_date.month) == month_key:
            month_completed_count += 1
            month_revenue_est += amount
        day_key = ref_date.isoformat()
        if day_key in daily_map:
            daily_map[day_key]["completed_count"] += 1
            daily_map[day_key]["revenue_est"] += amount

    return {
        "today_completed_count": today_completed_count,
        "today_revenue_est": today_revenue_est,
        "month_completed_count": month_completed_count,
        "month_revenue_est": month_revenue_est,
        "total_completed_count": total_completed_count,
        "total_revenue_est": total_revenue_est,
        "total_cancelled_count": total_cancelled_count,
        "unpriced_completed_count": unpriced_completed_count,
        "finalized_count": finalized_count,
        "paid_count": paid_count,
        "cod_count": cod_count,
        "daily": list(daily_map.values()),
    }


def build_alerts_payload() -> dict[str, Any]:
    repository.auto_close_stale_tickets(settings.ticket_auto_close_hours)
    conn = get_connection()
    try:
        latest_row = conn.execute(
            """
            SELECT o.id, o.order_code, o.items_text, o.buyer_type, o.status,
                   c.display_name, c.phone_number
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            ORDER BY o.id DESC
            LIMIT 1
            """
        ).fetchone()
        waiting_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM orders WHERE status = 'waiting_confirmation'"
        ).fetchone()["cnt"]
        active_orders_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM orders WHERE status IN ('waiting_confirmation', 'confirmed')"
        ).fetchone()["cnt"]
        active_tickets_count = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM admin_tickets t
            WHERE t.status IN ('waiting_admin', 'in_progress')
              AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.ticket_id = t.id)
            """
        ).fetchone()["cnt"]
        return {
            "latest_order_id": int(latest_row["id"]) if latest_row else 0,
            "waiting_orders": int(waiting_count),
            "active_orders": int(active_orders_count),
            "active_tickets": int(active_tickets_count),
            "latest_order": dict(latest_row) if latest_row else None,
        }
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

    orders = _fetch_orders(scope, limit=100)
    all_orders = _fetch_orders("all", limit=500)
    all_active_orders = [o for o in all_orders if o["status"] in ("waiting_confirmation", "confirmed")]
    sales = _compute_sales_summary(all_orders)
    standalone_tickets = _fetch_standalone_active_tickets()
    active_promos = promo_service.list_active_promos(include_sold_out=True)
    for p in active_promos:
        p["updated_at_label"] = format_timestamp_id(p.get("updated_at"))
    available_promos_count = sum(1 for p in active_promos if not p.get("is_sold_out"))
    active_promo = active_promos[-1] if active_promos else None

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
            "has_promo": available_promos_count > 0,
            "active_promos_count": available_promos_count,
        },
        "last_catalog_update": format_timestamp_id(product_service.get_last_updated_at()),
        "products": products,
        "orders": orders,
        "history_orders": all_orders[:200],
        "sales": sales,
        "standalone_tickets": standalone_tickets,
        "promo": active_promo,
        "promos": active_promos,
        "store_status": store_status_service.get_status(),
    }


def _csv_safe(value: Any) -> str:
    """Cegah CSV formula injection di Excel untuk teks bebas dari pelanggan."""
    if value is None:
        return ""
    text = str(value)
    if text == "-":
        return text
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def generate_orders_csv(orders: list[dict[str, Any]]) -> str:
    status_label = {
        "waiting_confirmation": "Menunggu",
        "confirmed": "Dikonfirmasi",
        "completed": "Selesai",
        "cancelled": "Batal",
    }
    pay_label = {
        "unpaid": "Belum Bayar",
        "paid": "Lunas",
        "cod": "COD",
    }
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Kode Order",
            "Waktu Masuk (WIB)",
            "Waktu Selesai (WIB)",
            "Status Order",
            "Status Bayar",
            "Tipe Pembeli",
            "Nama Pelanggan",
            "No WA",
            "Pesanan",
            "Potong / Catatan",
            "Serah Terima",
            "Alamat",
            "Jadwal",
            "Estimasi Awal (Rp)",
            "Harga Daging (Rp)",
            "Ongkir (Rp)",
            "Total Akhir (Rp)",
            "Sumber Nominal",
        ]
    )
    for o in orders:
        has_final = o.get("final_total") is not None
        final_val = o.get("final_total") if has_final else o.get("estimated_total")
        nominal_src = "Pasti" if has_final else ("Estimasi" if o.get("estimated_total") is not None else "-")
        writer.writerow(
            [
                _csv_safe(o.get("order_code")),
                _csv_safe(o.get("created_at_label") or _format_order_ts_wib(o.get("created_at"))),
                _csv_safe(o.get("closed_at_label") or _format_order_ts_wib(o.get("closed_at"))),
                _csv_safe(status_label.get(o.get("status"), o.get("status"))),
                _csv_safe("-" if o.get("status") == "cancelled" else pay_label.get(o.get("payment_status") or "unpaid", "Belum Bayar")),
                "Usaha" if o.get("buyer_type") == "b2b" else "Eceran",
                _csv_safe(o.get("display_name") or "Pelanggan"),
                _csv_safe(o.get("phone_number") or ""),
                _csv_safe(o.get("items_text") or ""),
                _csv_safe(o.get("cut_notes") or ""),
                _csv_safe(FULFILLMENT_LABELS.get(o.get("fulfillment_method"), o.get("fulfillment_method") or "")),
                _csv_safe(o.get("delivery_address") or ""),
                _csv_safe(SCHEDULE_LABELS.get(o.get("schedule_type"), o.get("schedule_type") or "")),
                "" if o.get("estimated_total") is None else int(o["estimated_total"]),
                "" if o.get("final_subtotal") is None else int(o["final_subtotal"]),
                int(o.get("shipping_fee") or 0),
                "" if final_val is None else int(final_val),
                nominal_src,
            ]
        )
    # UTF-8 BOM agar Excel langsung membaca karakter & kolom dengan benar.
    return "\ufeff" + buf.getvalue()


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


class ConfirmOrderPayload(BaseModel):
    final_subtotal: int
    shipping_fee: int = 0


class OrderPaymentPayload(BaseModel):
    payment_status: str


class PromoPayload(BaseModel):
    content: str
    max_orders: int | None = None
    fulfillment_scope: str = "all"
    reset_used: bool = False


class StoreStatusPayload(BaseModel):
    is_closed: bool
    reason: str | None = None
    reopen_date: str | None = None
    allow_po: bool = True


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


@router.get("/api/alerts")
async def get_alerts(request: Request) -> dict[str, Any]:
    require_admin_auth(request)
    return build_alerts_payload()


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


@router.post("/api/orders/{order_code}/confirm")
async def confirm_order(
    request: Request,
    order_code: str,
    payload: ConfirmOrderPayload,
) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        order = order_service.confirm_order_pricing(
            order_code=order_code,
            final_subtotal=payload.final_subtotal,
            shipping_fee=payload.shipping_fee,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_code} tidak ditemukan.")

    customer = repository.get_customer_by_id(order["customer_id"])
    company = knowledge_service.get_company_info()
    bill_text = order_service.format_payment_bill(order, company)

    wa_sent = False
    wa_notice = ""
    if customer and whatsapp_provider.is_configured:
        send_res = await whatsapp_provider.send_message(
            target=customer["phone_number"],
            message=bill_text,
            chat_id=customer.get("wa_chat_id"),
        )
        wa_sent = bool(send_res.get("success"))
        if not wa_sent:
            wa_notice = "Status tersimpan, tetapi pesan WA gagal terkirim. Silakan cek koneksi WAHA atau kirim manual."
    else:
        wa_notice = "Status tersimpan. WA belum aktif/terkonfigurasi, sehingga tagihan belum terkirim otomatis."

    if customer:
        message_service.save_message(
            customer_id=customer["id"],
            session_id=order.get("session_id"),
            ticket_id=order.get("ticket_id"),
            direction="outbound",
            sender_type="system",
            recipient_phone=customer["phone_number"],
            message_type="notification",
            content=bill_text,
            status="sent" if wa_sent else "pending",
        )

    return {
        "success": True,
        "order": order,
        "bill_message": bill_text,
        "wa_sent": wa_sent,
        "wa_notice": wa_notice,
    }


@router.post("/api/orders/{order_code}/payment")
async def mark_order_payment_endpoint(
    request: Request,
    order_code: str,
    payload: OrderPaymentPayload,
) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        order = order_service.mark_order_payment(order_code, payload.payment_status)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_code} tidak ditemukan.")

    if order.get("ticket_id"):
        repository.update_ticket_status(order["ticket_id"], status="closed")

    customer = repository.get_customer_by_id(order["customer_id"])
    if payload.payment_status == "paid":
        notice = (
            f"✅ Pembayaran untuk pesanan *{order['order_code']}* sudah kami terima! "
            "Terima kasih banyak sudah berbelanja di *PD. Daging Sapi HE Bungsu*. 🙏\n"
            "Ketik *MENU* kapan saja jika ingin cek harga atau pesan lagi ya."
        )
    else:
        notice = (
            f"✅ Pesanan *{order['order_code']}* dicatat sebagai *Tunai/COD* dan selesai! "
            "Terima kasih sudah berbelanja di *PD. Daging Sapi HE Bungsu*. 🙏\n"
            "Ketik *MENU* kapan saja jika ingin cek harga atau pesan lagi ya."
        )

    wa_sent = False
    wa_notice = ""
    if customer and whatsapp_provider.is_configured:
        send_res = await whatsapp_provider.send_message(
            target=customer["phone_number"],
            message=notice,
            chat_id=customer.get("wa_chat_id"),
        )
        wa_sent = bool(send_res.get("success"))
        if not wa_sent:
            wa_notice = "Order selesai tersimpan, tetapi pesan terima kasih WA gagal terkirim."
    else:
        wa_notice = "Order selesai tersimpan (WA belum aktif, notif pelanggan tidak terkirim otomatis)."

    if customer:
        message_service.save_message(
            customer_id=customer["id"],
            session_id=order.get("session_id"),
            ticket_id=order.get("ticket_id"),
            direction="outbound",
            sender_type="system",
            recipient_phone=customer["phone_number"],
            message_type="notification",
            content=notice,
            status="sent" if wa_sent else "pending",
        )

    return {
        "success": True,
        "order": order,
        "wa_sent": wa_sent,
        "wa_notice": wa_notice,
    }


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


@router.post("/api/promos")
async def add_promo_endpoint(request: Request, payload: PromoPayload) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        promo = promo_service.add_promo(
            payload.content,
            max_orders=payload.max_orders,
            fulfillment_scope=payload.fulfillment_scope,
            updated_by="admin-ui",
        )
        return {"success": True, "promo": promo}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.put("/api/promos/{promo_id}")
async def update_promo_endpoint(
    request: Request,
    promo_id: int,
    payload: PromoPayload,
) -> dict[str, Any]:
    require_admin_auth(request)
    try:
        promo = promo_service.update_promo(
            promo_id,
            payload.content,
            max_orders=payload.max_orders,
            fulfillment_scope=payload.fulfillment_scope,
            reset_used=payload.reset_used,
            updated_by="admin-ui",
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    if not promo:
        raise HTTPException(status_code=404, detail="Promo tidak ditemukan.")
    return {"success": True, "promo": promo}


@router.delete("/api/promos/{promo_id}")
async def deactivate_promo_endpoint(request: Request, promo_id: int) -> dict[str, Any]:
    require_admin_auth(request)
    ok = promo_service.deactivate_promo(promo_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Promo tidak ditemukan.")
    return {"success": True}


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


@router.get("/api/store-status")
async def get_store_status_endpoint(request: Request) -> dict[str, Any]:
    require_admin_auth(request)
    return store_status_service.get_status()


@router.post("/api/store-status")
async def update_store_status_endpoint(
    request: Request,
    payload: StoreStatusPayload,
) -> dict[str, Any]:
    require_admin_auth(request)
    status = store_status_service.set_status(
        is_closed=payload.is_closed,
        reason=payload.reason,
        reopen_date=payload.reopen_date,
        allow_po=payload.allow_po,
        updated_by="admin-ui",
    )
    return {"success": True, "store_status": status}


@router.get("/api/sales/export.csv")
async def export_sales_csv(request: Request, scope: str = "all") -> Response:
    require_admin_auth(request)
    orders = _fetch_orders("all", limit=5000)
    if scope == "completed":
        orders = [o for o in orders if o.get("status") == "completed"]
    elif scope == "cancelled":
        orders = [o for o in orders if o.get("status") == "cancelled"]

    csv_text = generate_orders_csv(orders)
    today_str = datetime.now(ZoneInfo(settings.timezone)).strftime("%Y-%m-%d")
    suffix = scope if scope in ("completed", "cancelled") else "semua"
    filename = f"rekap-order-he-bungsu-{suffix}-{today_str}.csv"
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
