
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.database import repository
from app.database.connection import database_transaction


def cleanup_old_data(retention_days: int = 30):
    """
    Membersihkan pesan dan event webhook yang melewati
    batas retensi.

    Sesi aktif yang sudah melewati expires_at akan diubah
    menjadi expired. Tiket aktif, products, orders, dan promos
    tidak dihapus oleh proses retensi.
    """

    if retention_days < 1:
        raise ValueError("retention_days minimal 1 hari.")

    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=retention_days)).isoformat()
    now_iso = now.isoformat()
    auto_closed = repository.auto_close_stale_tickets(settings.ticket_auto_close_hours)

    with database_transaction() as connection:
        # 1. Tandai sesi yang sudah melewati batas waktu.
        expired_sessions = connection.execute(
            """
            UPDATE sessions
            SET status = 'expired',
                ended_at = ?
            WHERE status = 'active'
              AND expires_at <= ?
            """,
            (now_iso, now_iso),
        ).rowcount

        # 2. Hapus processed_messages terlebih dahulu agar
        #    foreign key ke messages tidak menghalangi penghapusan.
        deleted_processed = connection.execute(
            """
            DELETE FROM processed_messages
            WHERE received_at < ?
               OR message_id IN (
                   SELECT id FROM messages
                   WHERE created_at < ?
               )
            """,
            (cutoff, cutoff),
        ).rowcount

        # 3. Hapus pesan yang melewati masa retensi.
        deleted_messages = connection.execute(
            """
            DELETE FROM messages
            WHERE created_at < ?
            """,
            (cutoff,),
        ).rowcount

        return {
            "expired_sessions": expired_sessions,
            "auto_closed_tickets": len(auto_closed),
            "deleted_processed_messages": deleted_processed,
            "deleted_messages": deleted_messages,
            "retention_days": retention_days,
        }
