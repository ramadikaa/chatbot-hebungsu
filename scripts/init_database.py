
from app.database.connection import initialize_database, DATABASE_PATH


if __name__ == "__main__":
    initialize_database()

    print("Database berhasil diinisialisasi.")
    print(f"Lokasi database: {DATABASE_PATH}")
