
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CSV_FILE = ROOT / "data" / "kpi_5min.csv"
DB_FILE = ROOT / "output" / "network.db"

# Independently deduplicate the original CSV using SQLite
test_db = sqlite3.connect(":memory:")

test_db.execute("""
    CREATE TABLE source_readings (
        cell_id TEXT,
        ts TEXT,
        ingest_seq INTEGER,
        PRIMARY KEY(cell_id, ts)
    )
""")

raw_count = 0

with open(CSV_FILE, encoding="utf-8-sig", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        raw_count += 1

        test_db.execute("""
            INSERT INTO source_readings
            VALUES (?, ?, ?)
            ON CONFLICT(cell_id, ts) DO UPDATE SET
                ingest_seq = excluded.ingest_seq
            WHERE excluded.ingest_seq > source_readings.ingest_seq
        """, (
            row["cell_id"],
            row["ts"],
            int(row["ingest_seq"])
        ))

source_clean = test_db.execute(
    "SELECT COUNT(*) FROM source_readings"
).fetchone()[0]

test_db.close()

# Check current database
conn = sqlite3.connect(DB_FILE)

db_clean = conn.execute(
    "SELECT COUNT(*) FROM readings"
).fetchone()[0]

conn.close()

print("\n========== FINAL COUNT VALIDATION ==========")
print("Original CSV rows:", raw_count)
print("Original CSV clean readings:", source_clean)
print("Current database readings:", db_clean)
print("Difference:", db_clean - source_clean)
print("============================================")
