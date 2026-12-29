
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


def initialize_database():
    """
    Membuat seluruh tabel berdasarkan schema.sql.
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
