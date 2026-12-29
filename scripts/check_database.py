from app.database.connection import get_connection

connection = get_connection()

tables = connection.execute(
    "SELECT name FROM sqlite_master WHERE type='table' "
    "AND name NOT LIKE 'sqlite_%'"
).fetchall()

print("TABLES:", [row["name"] for row in tables])

foreign_key = connection.execute(
    "PRAGMA foreign_keys"
).fetchone()[0]

print("FOREIGN KEY:", foreign_key)

connection.close()