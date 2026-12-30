
import sqlite3
from contextlib import contextmanager
from pathlib import Path


# Root direktori proyek
BASE_DIR = Path(__file__).resolve().parents[2]

# Lokasi database
DATABASE_DIR = BASE_DIR / "data"
DATABASE_PATH = DATABASE_DIR / "chatbot.db"


def get_connection():
    """
    Membuat koneksi SQLite.
    Foreign key diaktifkan pada setiap koneksi.
    """

    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30,
    )

    connection.row_factory = sqlite3.Row

    # Mengaktifkan foreign key
    connection.execute("PRAGMA foreign_keys = ON")

    # Mengatur waktu tunggu ketika database sedang terkunci
    connection.execute("PRAGMA busy_timeout = 30000")

    return connection


@contextmanager
def database_transaction():
    """
    Mengelola transaksi database.

    Berhasil  : COMMIT
    Gagal     : ROLLBACK
    Selesai   : CLOSE CONNECTION
    """

    connection = get_connection()

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def migrate_orders_payment_columns() -> list[str]:
    """
    Migrasi idempoten untuk menambahkan kolom harga pasti & status pembayaran
    pada tabel orders tanpa mengganggu data lama.
    """
    columns_to_add = [
        ("final_subtotal", "INTEGER"),
        ("shipping_fee", "INTEGER NOT NULL DEFAULT 0"),
        ("final_total", "INTEGER"),
        ("payment_status", "TEXT NOT NULL DEFAULT 'unpaid'"),
        ("confirmed_at", "DATETIME"),
        ("paid_at", "DATETIME"),
    ]
    added: list[str] = []
    connection = get_connection()
    try:
        rows = connection.execute("PRAGMA table_info(orders)").fetchall()
        if not rows:
            return added
        existing = {row["name"] for row in rows}
        for col_name, col_def in columns_to_add:
            if col_name not in existing:
                connection.execute(f"ALTER TABLE orders ADD COLUMN {col_name} {col_def}")
                added.append(col_name)
        if added:
            connection.commit()
        return added
    finally:
        connection.close()


def migrate_promos_quota_columns() -> list[str]:
    """
    Migrasi idempoten untuk menambahkan batas kuota pemesanan pada tabel promos
    tanpa mengganggu data promo yang sudah ada.
    """
    columns_to_add = [
        ("max_orders", "INTEGER"),
        ("used_orders", "INTEGER NOT NULL DEFAULT 0"),
        ("fulfillment_scope", "TEXT NOT NULL DEFAULT 'all'"),
    ]
    added: list[str] = []
    connection = get_connection()
    try:
        rows = connection.execute("PRAGMA table_info(promos)").fetchall()
        if not rows:
            return added
        existing = {row["name"] for row in rows}
        for col_name, col_def in columns_to_add:
            if col_name not in existing:
                connection.execute(f"ALTER TABLE promos ADD COLUMN {col_name} {col_def}")
                added.append(col_name)
        if added:
            connection.commit()
        return added
    finally:
        connection.close()


def migrate_store_status_table() -> bool:
    """Memastikan tabel store_status (1 baris status buka/libur toko) tersedia secara idempoten."""
    connection = get_connection()
    try:
        existed = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='store_status'"
        ).fetchone() is not None
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS store_status (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                is_closed INTEGER NOT NULL DEFAULT 0,
                reason TEXT,
                reopen_date TEXT,
                allow_po INTEGER NOT NULL DEFAULT 1,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_by TEXT,
                CHECK (is_closed IN (0, 1)),
                CHECK (allow_po IN (0, 1))
            )
            """
        )
        connection.execute(
            "INSERT OR IGNORE INTO store_status (id, is_closed, allow_po) VALUES (1, 0, 1)"
        )
        connection.commit()
        return not existed
    finally:
        connection.close()


def initialize_database():
    """
    Membuat seluruh tabel berdasarkan schema.sql dan menjalankan migrasi ringan.
    """

    schema_path = BASE_DIR / "app" / "database" / "schema.sql"

    if not schema_path.exists():
        raise FileNotFoundError(
            f"Database schema tidak ditemukan: {schema_path}"
        )

    schema = schema_path.read_text(encoding="utf-8")

    connection = get_connection()

    try:
        connection.executescript(schema)
        connection.commit()

    finally:
        connection.close()

    migrate_orders_payment_columns()
    migrate_promos_quota_columns()
    migrate_store_status_table()
