
import argparse
import csv
import sqlite3
import time

from pathlib import Path
from itertools import islice
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED


# Project paths
ROOT = Path(__file__).resolve().parents[1]
CSV_FILE = ROOT / "data" / "kpi_5min.csv"
DB_FILE = ROOT / "output" / "network.db"

BATCH_SIZE = 2000


# SQL: Keep the reading with the highest ingest_seq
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


# Worker function: Convert CSV strings into correct data types
def parse_batch(batch):

    result = []

    for row in batch:
        try:
            prb = row["prb_util"].strip()

            result.append((
                int(row["ingest_seq"]),
                row["ts"],
                row["cell_id"],
                int(row["dl_bytes_total"]),
                float(prb) if prb else None,
                int(row["rrc_conn"]),
                int(row["drop_calls"]),
                int(row["call_attempts"]),
                int(row["avail_sec"])
            ))

        except (ValueError, KeyError) as error:
            raise ValueError(
                f"Invalid row: {row}. Error: {error}"
            ) from error

    return result


# Read the CSV in small batches
def read_batches(counter):

    with open(CSV_FILE, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        while True:

            batch = list(islice(reader, BATCH_SIZE))

            if not batch:
                break

            counter[0] += len(batch)

            yield batch


# Create the SQLite database table
def create_database():

    DB_FILE.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_FILE)

    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")

    # Start fresh for every benchmark run
    conn.execute("DROP TABLE IF EXISTS readings")

    conn.execute("""
        CREATE TABLE readings (
            ingest_seq INTEGER NOT NULL,
            ts TEXT NOT NULL,
            cell_id TEXT NOT NULL,
            dl_bytes_total INTEGER NOT NULL,
            prb_util REAL,
            rrc_conn INTEGER,
            drop_calls INTEGER,
            call_attempts INTEGER,
            avail_sec INTEGER,
            PRIMARY KEY (cell_id, ts)
        )
    """)

    return conn


# Process the complete file
def run_pipeline(workers):

    if not CSV_FILE.exists():
        raise FileNotFoundError(
            f"CSV file not found: {CSV_FILE}"
        )

    conn = create_database()

    raw_counter = [0]

    start = time.perf_counter()

    try:

        conn.execute("BEGIN")

        if workers == 1:

            # Single-worker processing
            for batch in read_batches(raw_counter):

                parsed = parse_batch(batch)

                conn.executemany(INSERT_SQL, parsed)

        else:

            # Multiple-worker processing
            with ProcessPoolExecutor(
                max_workers=workers
            ) as executor:

                pending = set()

                for batch in read_batches(raw_counter):

                    pending.add(
                        executor.submit(parse_batch, batch)
                    )

                    # Keep only a limited number of batches in memory
                    if len(pending) >= workers * 2:

                        done, pending = wait(
                            pending,
                            return_when=FIRST_COMPLETED
                        )

                        for future in done:
                            conn.executemany(
                                INSERT_SQL,
                                future.result()
                            )

                # Process remaining batches
                while pending:

                    done, pending = wait(
                        pending,
                        return_when=FIRST_COMPLETED
                    )

                    for future in done:
                        conn.executemany(
                            INSERT_SQL,
                            future.result()
                        )

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        elapsed = time.perf_counter() - start

    # Count clean readings after duplicate removal
    clean_count = conn.execute(
        "SELECT COUNT(*) FROM readings"
    ).fetchone()[0]

    conn.close()

    duplicates = raw_counter[0] - clean_count

    speed = raw_counter[0] / elapsed if elapsed else 0

    print("\n========== PIPELINE RESULTS ==========")
    print("Workers:", workers)
    print("Raw readings:", raw_counter[0])
    print("Clean readings:", clean_count)
    print("Duplicates removed:", duplicates)
    print("Time taken:", round(elapsed, 3), "seconds")
    print("Processing speed:", round(speed, 2), "rows/second")
    print("Database:", DB_FILE)
    print("======================================")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--workers",
        type=int,
        default=4
    )

    args = parser.parse_args()

    if args.workers < 1:
        parser.error("Workers must be at least 1")

    run_pipeline(args.workers)
