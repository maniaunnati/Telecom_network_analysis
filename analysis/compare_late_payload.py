
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DB = ROOT / "output" / "network.db"
LATE = ROOT / "data" / "kpi_late.csv"

same = 0
different = 0

conn = sqlite3.connect(DB)

with open(LATE, encoding="utf-8-sig", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        existing = conn.execute("""
            SELECT ingest_seq, dl_bytes_total, prb_util,
                   rrc_conn, drop_calls, call_attempts, avail_sec
            FROM readings
            WHERE cell_id = ? AND ts = ?
        """, (row["cell_id"], row["ts"])).fetchone()

        incoming = (
            int(row["ingest_seq"]),
            int(row["dl_bytes_total"]),
            float(row["prb_util"]) if row["prb_util"].strip() else None,
            int(row["rrc_conn"]),
            int(row["drop_calls"]),
            int(row["call_attempts"]),
            int(row["avail_sec"])
        )

        if existing == incoming:
            same += 1
        else:
            different += 1
            print("PAYLOAD DIFFERENCE:", row["cell_id"], row["ts"])
            print("Existing:", existing)
            print("Incoming:", incoming)

conn.close()

print("\n========== PAYLOAD COMPARISON ==========")
print("Identical records:", same)
print("Different records:", different)
