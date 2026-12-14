
import csv
import sqlite3
from pathlib import Path
from itertools import islice
import time

ROOT = Path(__file__).resolve().parents[1]

LATE_FILE = ROOT / "data" / "kpi_late.csv"
DB_FILE = ROOT / "output" / "network.db"

BATCH_SIZE = 2000

INSERT_SQL = """
INSERT INTO readings (
    ingest_seq, ts, cell_id, dl_bytes_total,
    prb_util, rrc_conn, drop_calls,
    call_attempts, avail_sec
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

ON CONFLICT(cell_id, ts) DO UPDATE SET
    ingest_seq = excluded.ingest_seq,
    dl_bytes_total = excluded.dl_bytes_total,
    prb_util = excluded.prb_util,
    rrc_conn = excluded.rrc_conn,
    drop_calls = excluded.drop_calls,
    call_attempts = excluded.call_attempts,
    avail_sec = excluded.avail_sec

WHERE excluded.ingest_seq > readings.ingest_seq
"""


def parse_row(row):

    prb = row["prb_util"].strip()

    return (
        int(row["ingest_seq"]),
        row["ts"],
        row["cell_id"],
        int(row["dl_bytes_total"]),
        float(prb) if prb else None,
        int(row["rrc_conn"]),
        int(row["drop_calls"]),
        int(row["call_attempts"]),
        int(row["avail_sec"])
    )


def main():

    if not LATE_FILE.exists():
        raise FileNotFoundError(f"Missing file: {LATE_FILE}")

    if not DB_FILE.exists():
        raise FileNotFoundError(f"Missing database: {DB_FILE}")

    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA busy_timeout=5000")

    total_rows = 0
    applied_changes = 0
    affected_cells = set()

    start = time.perf_counter()

    try:

        with open(
            LATE_FILE, "r",
            newline="", encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            expected = {
                "ingest_seq", "ts", "cell_id",
                "dl_bytes_total", "prb_util",
                "rrc_conn", "drop_calls",
                "call_attempts", "avail_sec"
            }

            if not reader.fieldnames or not expected.issubset(reader.fieldnames):
                raise ValueError(
                    f"Unexpected CSV columns: {reader.fieldnames}"
                )

            with conn:

                while True:

                    batch = list(islice(reader, BATCH_SIZE))

                    if not batch:
                        break

                    parsed = [parse_row(row) for row in batch]

                    before = conn.total_changes

                    conn.executemany(INSERT_SQL, parsed)

                    applied_changes += (
                        conn.total_changes - before
                    )

                    total_rows += len(batch)

                    affected_cells.update(
                        row["cell_id"] for row in batch
                    )

    finally:
        conn.close()

    elapsed = time.perf_counter() - start

    print("\n========== LATE DATA UPDATE ==========")
    print("Late rows read:", total_rows)
    print("Rows inserted/replaced:", applied_changes)
    print("Rows ignored (older duplicate):",
          total_rows - applied_changes)
    print("Affected cells:", len(affected_cells))
    print("Time taken:", round(elapsed, 3), "seconds")
    print("Original feed re-read: NO")
    print("Database updated:", DB_FILE)
    print("======================================")


if __name__ == "__main__":
    main()
