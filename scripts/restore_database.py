
import sqlite3
import sys
import uuid
from pathlib import Path

from app.database.connection import DATABASE_PATH


REQUIRED_TABLES = {
    "customers",
    "sessions",
    "admin_tickets",
    "messages",
    "processed_messages",
}


def restore_database(
    backup_path: Path,
    destination_path: Path,
) -> Path:
    """Memulihkan database dari file backup ke lokasi tujuan."""

    backup_path = Path(backup_path).resolve()
    destination_path = Path(destination_path).resolve()

    if not backup_path.exists():
        raise FileNotFoundError(
            f"File backup tidak ditemukan: {backup_path}"
        )

    if backup_path == destination_path:
        raise ValueError(
            "File backup dan tujuan restore tidak boleh sama."
        )

    destination_path.parent.mkdir(parents=True, exist_ok=True)

    # Validasi file backup sebelum proses restore.
    source = sqlite3.connect(
        f"{backup_path.as_uri()}?mode=ro",
        uri=True,
    )

    try:
        integrity = source.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"Backup tidak valid: {integrity}"
            )

        tables = {
            row[0]
            for row in source.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()
        }

        if not REQUIRED_TABLES.issubset(tables):
            raise RuntimeError(
                "Backup tidak memiliki seluruh tabel utama."
            )

        foreign_key_errors = source.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_errors:
            raise RuntimeError(
                "Backup memiliki pelanggaran foreign key."
            )

        # Restore ke file sementara terlebih dahulu.
        temporary_path = destination_path.with_name(
            f"{destination_path.stem}_{uuid.uuid4().hex}.tmp"
            f"{destination_path.suffix}"
        )

        destination = sqlite3.connect(temporary_path)

        try:
            source.backup(destination)

            restored_integrity = destination.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            if restored_integrity != "ok":
                raise RuntimeError(
                    f"Hasil restore tidak valid: {restored_integrity}"
                )

            restored_foreign_keys = destination.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if restored_foreign_keys:
                raise RuntimeError(
                    "Hasil restore memiliki pelanggaran foreign key."
                )

        finally:
            destination.close()

    finally:
        source.close()

    try:
        # Mengganti file tujuan setelah restore tervalidasi.
        temporary_path.replace(destination_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    return destination_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(
            "Penggunaan: python -m scripts.restore_database "
            "<path_file_backup>"
        )
        sys.exit(1)

    backup_file = Path(sys.argv[1])

    print("PERINGATAN: Restore akan mengganti database tujuan.")
    print(f"Database tujuan: {DATABASE_PATH}")
    print(f"File backup   : {backup_file}")

    if input("Lanjutkan restore? (y/n): ").strip().lower() != "y":
        print("Restore dibatalkan.")
        sys.exit(0)

    restored_path = restore_database(
        backup_path=backup_file,
        destination_path=DATABASE_PATH,
    )

    print("RESTORE DATABASE BERHASIL")
    print(f"Database dipulihkan: {restored_path}")
