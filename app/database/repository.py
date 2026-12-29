
from app.database.connection import database_transaction, get_connection
import json
from datetime import datetime, timedelta, timezone
import uuid


# ==========================================
# CUSTOMERS
# ==========================================

def create_customer(phone_number: str, display_name: str | None = None):
    """
    Membuat pelanggan baru berdasarkan nomor WhatsApp.
    """

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            INSERT INTO customers (phone_number, display_name)
            VALUES (?, ?)
            """,
            (phone_number, display_name),
        )

        customer_id = cursor.lastrowid

        customer = connection.execute(
            "SELECT * FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()

        return dict(customer)


def get_customer_by_id(customer_id: int):
    """Mencari pelanggan berdasarkan ID."""

    connection = get_connection()

    try:
        customer = connection.execute(
            "SELECT * FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()

        return dict(customer) if customer else None

    finally:
        connection.close()


def get_customer_by_phone(phone_number: str):
    """Mencari pelanggan berdasarkan nomor WhatsApp."""

    connection = get_connection()

    try:
        customer = connection.execute(
            "SELECT * FROM customers WHERE phone_number = ?",
            (phone_number,),
        ).fetchone()

        return dict(customer) if customer else None

    finally:
        connection.close()


def update_customer(
    customer_id: int,
    display_name: str | None = None,
):
    """Memperbarui nama pelanggan."""

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE customers
            SET display_name = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (display_name, customer_id),
        )

        if cursor.rowcount == 0:
            return None

        customer = connection.execute(
            "SELECT * FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()

        return dict(customer)


def delete_customer(customer_id: int):
    """Menghapus pelanggan berdasarkan ID."""

    with database_transaction() as connection:
        cursor = connection.execute(
            "DELETE FROM customers WHERE id = ?",
            (customer_id,),
        )

        return cursor.rowcount > 0


# ==========================================
# SESSIONS
# ==========================================

def create_session(
    customer_id: int,
    timeout_minutes: int = 30,
    current_intent: str | None = None,
    flow_state: str | None = None,
    context: dict | None = None,
):
    """Membuat sesi percakapan baru."""

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=timeout_minutes)

    context_json = (
        json.dumps(context, ensure_ascii=False)
        if context is not None
        else None
    )

    with database_transaction() as connection:
        # Pastikan pelanggan tidak memiliki sesi aktif.
        active_session = connection.execute(
            """
            SELECT id FROM sessions
            WHERE customer_id = ? AND status = 'active'
            """,
            (customer_id,),
        ).fetchone()

        if active_session:
            raise ValueError(
                "Pelanggan masih memiliki sesi aktif."
            )

        cursor = connection.execute(
            """
            INSERT INTO sessions (
                customer_id,
                status,
                current_intent,
                flow_state,
                context_json,
                started_at,
                last_activity_at,
                expires_at
            )
            VALUES (?, 'active', ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                current_intent,
                flow_state,
                context_json,
                now.isoformat(),
                now.isoformat(),
                expires_at.isoformat(),
            ),
        )

        session = connection.execute(
            "SELECT * FROM sessions WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

        return dict(session)


def get_session_by_id(session_id: int):
    """Mencari sesi berdasarkan ID."""

    connection = get_connection()

    try:
        session = connection.execute(
            "SELECT * FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()

        return dict(session) if session else None

    finally:
        connection.close()


def get_active_session(customer_id: int):
    """Mengambil sesi aktif milik pelanggan."""

    connection = get_connection()

    try:
        session = connection.execute(
            """
            SELECT * FROM sessions
            WHERE customer_id = ? AND status = 'active'
            """,
            (customer_id,),
        ).fetchone()

        return dict(session) if session else None

    finally:
        connection.close()


def update_session_activity(
    session_id: int,
    timeout_minutes: int = 30,
):
    """Memperbarui aktivitas dan waktu kedaluwarsa sesi."""

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=timeout_minutes)

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE sessions
            SET last_activity_at = ?,
                expires_at = ?
            WHERE id = ? AND status = 'active'
            """,
            (
                now.isoformat(),
                expires_at.isoformat(),
                session_id,
            ),
        )

        if cursor.rowcount == 0:
            return None

        session = connection.execute(
            "SELECT * FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()

        return dict(session)


def expire_session(session_id: int):
    """Mengakhiri sesi aktif."""

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE sessions
            SET status = 'expired',
                ended_at = ?
            WHERE id = ? AND status = 'active'
            """,
            (now, session_id),
        )

        return cursor.rowcount > 0


# ==========================================
# ADMIN TICKETS
# ==========================================

def create_ticket(
    customer_id: int,
    originating_session_id: int | None = None,
    summary: str | None = None,
):
    """Membuat tiket baru atau menggunakan tiket aktif yang sudah ada."""

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        # Cek apakah pelanggan sudah memiliki tiket aktif.
        existing_ticket = connection.execute(
            """
            SELECT * FROM admin_tickets
            WHERE customer_id = ?
              AND status IN ('waiting_admin', 'in_progress')
            """,
            (customer_id,),
        ).fetchone()

        if existing_ticket:
            return dict(existing_ticket)

        # Kode sementara dibuat unik sebelum diganti berdasarkan ID.
        temporary_code = f"TEMP-{uuid.uuid4().hex}"

        cursor = connection.execute(
            """
            INSERT INTO admin_tickets (
                ticket_code,
                customer_id,
                originating_session_id,
                status,
                summary,
                created_at,
                updated_at,
                last_customer_message_at
            )
            VALUES (?, ?, ?, 'waiting_admin', ?, ?, ?, ?)
            """,
            (
                temporary_code,
                customer_id,
                originating_session_id,
                summary,
                now,
                now,
                now,
            ),
        )

        ticket_id = cursor.lastrowid
        ticket_code = f"T-{ticket_id}"

        connection.execute(
            """
            UPDATE admin_tickets
            SET ticket_code = ?
            WHERE id = ?
            """,
            (ticket_code, ticket_id),
        )

        ticket = connection.execute(
            "SELECT * FROM admin_tickets WHERE id = ?",
            (ticket_id,),
        ).fetchone()

        return dict(ticket)


def get_ticket_by_id(ticket_id: int):
    """Mencari tiket berdasarkan ID."""

    connection = get_connection()

    try:
        ticket = connection.execute(
            "SELECT * FROM admin_tickets WHERE id = ?",
            (ticket_id,),
        ).fetchone()

        return dict(ticket) if ticket else None

    finally:
        connection.close()


def get_ticket_by_code(ticket_code: str):
    """Mencari tiket berdasarkan kode."""

    connection = get_connection()

    try:
        ticket = connection.execute(
            "SELECT * FROM admin_tickets WHERE ticket_code = ?",
            (ticket_code,),
        ).fetchone()

        return dict(ticket) if ticket else None

    finally:
        connection.close()


def get_active_ticket(customer_id: int):
    """Mengambil tiket aktif milik pelanggan."""

    connection = get_connection()

    try:
        ticket = connection.execute(
            """
            SELECT * FROM admin_tickets
            WHERE customer_id = ?
              AND status IN ('waiting_admin', 'in_progress')
            """,
            (customer_id,),
        ).fetchone()

        return dict(ticket) if ticket else None

    finally:
        connection.close()


def update_ticket_status(
    ticket_id: int,
    status: str,
    assigned_admin_phone: str | None = None,
):
    """Memperbarui status tiket."""

    if status not in ("waiting_admin", "in_progress", "closed"):
        raise ValueError("Status tiket tidak valid.")

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE admin_tickets
            SET status = ?,
                assigned_admin_phone = COALESCE(?, assigned_admin_phone),
                updated_at = ?,
                closed_at = ?
            WHERE id = ?
            """,
            (
                status,
                assigned_admin_phone,
                now,
                now if status == "closed" else None,
                ticket_id,
            ),
        )

        if cursor.rowcount == 0:
            return None

        ticket = connection.execute(
            "SELECT * FROM admin_tickets WHERE id = ?",
            (ticket_id,),
        ).fetchone()

        return dict(ticket)


def touch_ticket_activity(ticket_id: int, actor: str = "customer"):
    """Memperbarui timestamp aktivitas terakhir tiket agar tidak auto-close saat masih aktif."""
    if actor not in ("customer", "admin"):
        raise ValueError("Actor tidak valid.")

    now = datetime.now(timezone.utc).isoformat()
    column = "last_admin_reply_at" if actor == "admin" else "last_customer_message_at"

    with database_transaction() as connection:
        connection.execute(
            f"""
            UPDATE admin_tickets
            SET {column} = ?,
                updated_at = ?
            WHERE id = ? AND status IN ('waiting_admin', 'in_progress')
            """,
            (now, now, ticket_id),
        )


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def auto_close_stale_tickets(max_idle_hours: int = 12) -> list[dict]:
    """Menutup otomatis tiket aktif yang tidak ada aktivitas melewati max_idle_hours."""
    if max_idle_hours < 1:
        raise ValueError("max_idle_hours minimal 1 jam.")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max_idle_hours)
    now_iso = now.isoformat()
    closed: list[dict] = []

    with database_transaction() as connection:
        rows = connection.execute(
            """
            SELECT * FROM admin_tickets
            WHERE status IN ('waiting_admin', 'in_progress')
            """
        ).fetchall()

        for row in rows:
            ticket = dict(row)
            candidates = [
                _parse_iso_utc(ticket.get("last_admin_reply_at")),
                _parse_iso_utc(ticket.get("last_customer_message_at")),
                _parse_iso_utc(ticket.get("updated_at")),
                _parse_iso_utc(ticket.get("created_at")),
            ]
            timestamps = [ts for ts in candidates if ts is not None]
            last_activity = max(timestamps) if timestamps else None
            if last_activity is not None and last_activity <= cutoff:
                connection.execute(
                    """
                    UPDATE admin_tickets
                    SET status = 'closed',
                        updated_at = ?,
                        closed_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, now_iso, ticket["id"]),
                )
                ticket["status"] = "closed"
                ticket["closed_at"] = now_iso
                closed.append(ticket)

    return closed


# ==========================================
# MESSAGES
# ==========================================

def create_message(
    customer_id: int | None = None,
    session_id: int | None = None,
    ticket_id: int | None = None,
    provider_message_id: str | None = None,
    provider_inbox_id: str | None = None,
    direction: str = "inbound",
    sender_type: str = "customer",
    sender_phone: str | None = None,
    recipient_phone: str | None = None,
    message_type: str = "text",
    content: str | None = None,
    status: str = "received",
    provider_timestamp: str | None = None,
):
    """Menyimpan pesan masuk, keluar, atau internal."""

    valid_directions = ("inbound", "outbound", "internal")
    valid_senders = ("customer", "admin", "bot", "system")
    valid_types = ("text", "command", "notification", "other")
    valid_statuses = (
        "received", "processing", "processed",
        "pending", "sent", "failed", "ignored"
    )

    if direction not in valid_directions:
        raise ValueError("Direction pesan tidak valid.")

    if sender_type not in valid_senders:
        raise ValueError("Sender type tidak valid.")

    if message_type not in valid_types:
        raise ValueError("Message type tidak valid.")

    if status not in valid_statuses:
        raise ValueError("Status pesan tidak valid.")

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            INSERT INTO messages (
                customer_id,
                session_id,
                ticket_id,
                provider_message_id,
                provider_inbox_id,
                direction,
                sender_type,
                sender_phone,
                recipient_phone,
                message_type,
                content,
                status,
                provider_timestamp,
                created_at,
                sent_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                session_id,
                ticket_id,
                provider_message_id,
                provider_inbox_id,
                direction,
                sender_type,
                sender_phone,
                recipient_phone,
                message_type,
                content,
                status,
                provider_timestamp,
                now,
                now if status == "sent" else None,
            ),
        )

        message = connection.execute(
            "SELECT * FROM messages WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

        return dict(message)


def get_message_by_id(message_id: int):
    """Mengambil pesan berdasarkan ID."""

    connection = get_connection()

    try:
        message = connection.execute(
            "SELECT * FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()

        return dict(message) if message else None

    finally:
        connection.close()


def get_messages_by_customer(
    customer_id: int,
    limit: int = 50,
):
    """Mengambil riwayat pesan pelanggan."""

    connection = get_connection()

    try:
        messages = connection.execute(
            """
            SELECT * FROM messages
            WHERE customer_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (customer_id, limit),
        ).fetchall()

        return [dict(message) for message in messages]

    finally:
        connection.close()


def get_messages_by_session(
    session_id: int,
    limit: int = 50,
):
    """
    Mengambil riwayat pesan berdasarkan sesi tertentu.
    Hasil diurutkan dari pesan terbaru ke terlama.
    """

    if limit < 1:
        raise ValueError("Limit harus lebih besar dari 0.")

    connection = get_connection()

    try:
        messages = connection.execute(
            """
            SELECT * FROM messages
            WHERE session_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()

        return [dict(message) for message in messages]

    finally:
        connection.close()

def get_messages_by_ticket(ticket_id: int):
    """Mengambil seluruh pesan yang terkait dengan tiket."""

    connection = get_connection()

    try:
        messages = connection.execute(
            """
            SELECT * FROM messages
            WHERE ticket_id = ?
            ORDER BY created_at ASC, id ASC
            """,
            (ticket_id,),
        ).fetchall()

        return [dict(message) for message in messages]

    finally:
        connection.close()


def update_message_status(
    message_id: int,
    status: str,
    error_detail: str | None = None,
):
    """Memperbarui status pengiriman atau pemrosesan pesan."""

    valid_statuses = (
        "received", "processing", "processed",
        "pending", "sent", "failed", "ignored"
    )

    if status not in valid_statuses:
        raise ValueError("Status pesan tidak valid.")

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE messages
            SET status = ?,
                error_detail = ?,
                sent_at = CASE
                    WHEN ? = 'sent' THEN ?
                    ELSE sent_at
                END
            WHERE id = ?
            """,
            (status, error_detail, status, now, message_id),
        )

        if cursor.rowcount == 0:
            return None

        message = connection.execute(
            "SELECT * FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()

        return dict(message)


# ==========================================
# PROCESSED MESSAGES
# ==========================================

def register_processed_message(
    event_fingerprint: str,
    provider_event_id: str | None = None,
    message_id: int | None = None,
):
    """Mendaftarkan event webhook agar tidak diproses dua kali."""

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        try:
            cursor = connection.execute(
                """
                INSERT INTO processed_messages (
                    provider_event_id,
                    event_fingerprint,
                    message_id,
                    processing_status,
                    received_at
                )
                VALUES (?, ?, ?, 'received', ?)
                """,
                (
                    provider_event_id,
                    event_fingerprint,
                    message_id,
                    now,
                ),
            )

            return {
                "id": cursor.lastrowid,
                "is_duplicate": False,
                "processing_status": "received",
            }

        except Exception as error:
            if "UNIQUE constraint failed" not in str(error):
                raise

            existing = connection.execute(
                """
                SELECT * FROM processed_messages
                WHERE event_fingerprint = ?
                   OR (
                       provider_event_id IS NOT NULL
                       AND provider_event_id = ?
                   )
                LIMIT 1
                """,
                (event_fingerprint, provider_event_id),
            ).fetchone()

            if existing is None:
                raise

            return {
                "id": existing["id"],
                "is_duplicate": True,
                "processing_status": existing["processing_status"],
            }


def get_processed_message(processed_message_id: int):
    """Mengambil data pemrosesan berdasarkan ID."""

    connection = get_connection()

    try:
        result = connection.execute(
            """
            SELECT * FROM processed_messages
            WHERE id = ?
            """,
            (processed_message_id,),
        ).fetchone()

        return dict(result) if result else None

    finally:
        connection.close()


def update_processed_message_status(
    processed_message_id: int,
    status: str,
    error_message: str | None = None,
):
    """Memperbarui status pemrosesan event."""

    valid_statuses = (
        "received", "processed", "failed", "ignored"
    )

    if status not in valid_statuses:
        raise ValueError("Status pemrosesan tidak valid.")

    now = datetime.now(timezone.utc).isoformat()

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE processed_messages
            SET processing_status = ?,
                processed_at = ?,
                error_message = ?
            WHERE id = ?
            """,
            (
                status,
                now if status == "processed" else None,
                error_message,
                processed_message_id,
            ),
        )

        if cursor.rowcount == 0:
            return None

        result = connection.execute(
            """
            SELECT * FROM processed_messages
            WHERE id = ?
            """,
            (processed_message_id,),
        ).fetchone()

        return dict(result)


# ==========================================
# HE BUNGSU HELPERS (CHAT ID & SESSION STATE)
# ==========================================

def update_customer_chat_id(customer_id: int, wa_chat_id: str | None):
    """Menyimpan chatId WAHA utuh (`@c.us` / `@lid`) untuk membalas pelanggan."""
    if not wa_chat_id:
        return None

    with database_transaction() as connection:
        cursor = connection.execute(
            """
            UPDATE customers
            SET wa_chat_id = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (wa_chat_id, customer_id),
        )
        if cursor.rowcount == 0:
            return None
        row = connection.execute(
            "SELECT * FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        return dict(row)


def get_session_context(session_id: int) -> dict:
    """Membaca `context_json` sesi sebagai dict (aman jika kosong/rusak)."""
    session = get_session_by_id(session_id)
    if not session or not session.get("context_json"):
        return {}
    try:
        parsed = json.loads(session["context_json"])
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, TypeError):
        return {}


_UNSET = object()


def update_session_state(
    session_id: int,
    current_intent: str | None | object = _UNSET,
    flow_state: str | None | object = _UNSET,
    context: dict | None | object = _UNSET,
):
    """Memperbarui state alur & konteks sesi secara parsial."""
    updates: list[str] = []
    params: list = []

    if current_intent is not _UNSET:
        updates.append("current_intent = ?")
        params.append(current_intent)
    if flow_state is not _UNSET:
        updates.append("flow_state = ?")
        params.append(flow_state)
    if context is not _UNSET:
        updates.append("context_json = ?")
        params.append(
            json.dumps(context, ensure_ascii=False)
            if context is not None
            else None
        )

    if not updates:
        return get_session_by_id(session_id)

    params.append(session_id)

    with database_transaction() as connection:
        cursor = connection.execute(
            f"""
            UPDATE sessions
            SET {', '.join(updates)}
            WHERE id = ?
            """,
            params,
        )
        if cursor.rowcount == 0:
            return None
        row = connection.execute(
            "SELECT * FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        return dict(row)
