
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DB = ROOT / "output" / "network.db"
LATE = ROOT / "data" / "kpi_late.csv"

conn = sqlite3.connect(DB)

new_keys = 0
higher_seq = 0
ignored = 0
examples = []

with open(LATE, encoding="utf-8-sig", newline="") as file:

    for row in csv.DictReader(file):

        existing = conn.execute("""
            SELECT ingest_seq
            FROM readings
            WHERE cell_id = ? AND ts = ?
        """, (row["cell_id"], row["ts"])).fetchone()

        if existing is None:
            new_keys += 1
            result = "NEW READING"

        elif int(row["ingest_seq"]) > existing[0]:
            higher_seq += 1
            result = "HIGHER SEQUENCE"

        else:
            ignored += 1
            result = "OLDER OR EQUAL SEQUENCE"

        if len(examples) < 10:
            examples.append((
                row["cell_id"],
                row["ts"],
                row["ingest_seq"],
                existing[0] if existing else None,
                result
            ))

conn.close()

print("\n========== LATE DATA VERIFICATION ==========")
print("New readings:", new_keys)
print("Higher sequence replacements:", higher_seq)
print("Older/equal duplicates:", ignored)

print("\nFirst 10 comparisons:")

for item in examples:
    print(item)

print("\nDIAGNOSTIC COMPLETED")
