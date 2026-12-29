
from app.database.retention import cleanup_old_data


if __name__ == "__main__":
    result = cleanup_old_data(retention_days=30)

    print("DATA RETENTION BERHASIL")
    print(f"Sesi kedaluwarsa       : {result['expired_sessions']}")
    print(f"Processed messages     : {result['deleted_processed_messages']}")
    print(f"Messages dihapus       : {result['deleted_messages']}")
    print(f"Masa retensi           : {result['retention_days']} hari")
