
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.database.connection import DATABASE_PATH


BASE_DIR = Path(__file__).resolve().parents[1]
BACKUP_DIR = BASE_DIR / "data" / "backups"


def backup_database(destination_path: Path | None = None) -> Path:
    """Membuat backup database SQLite menggunakan Backup API."""

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database utama tidak ditemukan: {DATABASE_PATH}"
        )

    if destination_path is None:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        destination_path = BACKUP_DIR / f"chatbot_{timestamp}.db"
    else:
        destination_path = Path(destination_path)
        destination_path.parent.mkdir(parents=True, exist_ok=True)

    if destination_path.resolve() == DATABASE_PATH.resolve():
        raise ValueError("Lokasi backup tidak boleh sama dengan database utama.")

    if destination_path.exists():
        raise FileExistsError(
            f"File backup sudah ada: {destination_path}"
        )

    source = sqlite3.connect(DATABASE_PATH, timeout=30)
    destination = sqlite3.connect(destination_path)

    try:
        source.backup(destination)

        integrity = destination.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"Backup database tidak valid: {integrity}"
            )

    except Exception:
        destination.close()
        source.close()

        if destination_path.exists():
            destination_path.unlink()

        raise

    else:
        destination.close()
        source.close()

    return destination_path


if __name__ == "__main__":
    backup_path = backup_database()

    print("BACKUP DATABASE BERHASIL")
    print(f"Database utama : {DATABASE_PATH}")
    print(f"File backup    : {backup_path}")
