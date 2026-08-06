import sqlite3

conn = sqlite3.connect('chronos_dev.db')
cursor = conn.cursor()

# List all tables
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [row[0] for row in cursor.fetchall()]
print("Tables:", tables)

# Check documents
cursor.execute("SELECT COUNT(*) FROM documents")
doc_count = cursor.fetchone()[0]
print(f"\nDocuments: {doc_count}")

if doc_count > 0:
    cursor.execute("SELECT id, filename, status FROM documents LIMIT 5")
    print("\nSample documents:")
    for row in cursor.fetchall():
        print(f"  - {row[1]} (status: {row[2]})")

conn.close()
