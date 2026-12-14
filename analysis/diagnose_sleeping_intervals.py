
import csv
import sqlite3

from pathlib import Path
from datetime import datetime, timedelta, timezone


ROOT = Path(__file__).resolve().parents[1]

DB_FILE = ROOT / "output" / "network.db"
CELLS_FILE = ROOT / "data" / "cells.csv"
OUTPUT_FILE = ROOT / "output" / "interval_sleeping_diagnostics.csv"

UTC = timezone.utc
DAY1 = "2026-12-07"
DAY2 = "2026-12-08"
SLOTS = 288


def load_cells():

    cells = {}

    with open(CELLS_FILE, encoding="utf-8-sig", newline="") as file:

        for row in csv.DictReader(file):

            cells[row["cell_id"]] = row

    return cells


def main():

    cells = load_cells()

    data = {
        cell: {
            DAY1: [None] * SLOTS,
            DAY2: [None] * SLOTS
        }
        for cell in cells
    }

    conn = sqlite3.connect(DB_FILE)

    cursor = conn.execute("""
        SELECT cell_id, ts, dl_bytes_total, avail_sec
        FROM readings
        ORDER BY cell_id, ts
    """)

    previous_cell = None
    previous_counter = None
    previous_ts = None

    for cell, ts, counter, avail in cursor:

        timestamp = datetime.fromisoformat(
            ts.replace("Z", "+00:00")
        )

        if cell != previous_cell:
            previous_cell = cell
            previous_counter = None
            previous_ts = None

        # R3: Calculate traffic
        if previous_counter is None:
            traffic = 0
        elif counter >= previous_counter:
            traffic = counter - previous_counter
        else:
            traffic = counter

        # Only attribute a delta to a 5-minute slot
        # when the previous reading was exactly 5 minutes earlier.
        valid = (
            previous_ts is not None
            and timestamp - previous_ts == timedelta(minutes=5)
        )

        day = timestamp.date().isoformat()

        if day in (DAY1, DAY2):

            slot = timestamp.hour * 12 + timestamp.minute // 5

            data[cell][day][slot] = {
                "traffic": traffic,
                "available": avail > 0,
                "valid": valid
            }

        previous_counter = counter
        previous_ts = timestamp

    conn.close()

    results = []

    for cell, days in data.items():

        # Ignore permanently decommissioned cells
        # before the end of Day 2.
        decommissioned = cells[cell]["decommissioned_at"].strip()

        if decommissioned:
            dt = datetime.fromisoformat(
                decommissioned.replace("Z", "+00:00")
            )

            if dt < datetime(2026, 12, 9, tzinfo=UTC):
                continue

        day1 = days[DAY1]
        day2 = days[DAY2]

        baseline_slots = 0
        matched_slots = 0
        zero_traffic_slots = 0

        longest_run = 0
        current_run = 0
        run_start = None
        longest_start = None

        for slot in range(SLOTS):

            old = day1[slot]
            new = day2[slot]

            # Day 1 must have genuine positive traffic
            if (
                old is None
                or not old["valid"]
                or old["traffic"] <= 0
            ):
                current_run = 0
                continue

            baseline_slots += 1

            # Day 2 must contain a valid, available reading
            if (
                new is None
                or not new["valid"]
                or not new["available"]
            ):
                current_run = 0
                continue

            matched_slots += 1

            if new["traffic"] == 0:

                zero_traffic_slots += 1

                if current_run == 0:
                    run_start = slot

                current_run += 1

                if current_run > longest_run:
                    longest_run = current_run
                    longest_start = run_start

            else:
                current_run = 0

        zero_percentage = (
            zero_traffic_slots / matched_slots * 100
            if matched_slots else 0
        )

        longest_minutes = longest_run * 5

        results.append({
            "cell_id": cell,
            "site_id": cells[cell]["site_id"],
            "vendor": cells[cell]["vendor"],
            "baseline_slots": baseline_slots,
            "matched_slots": matched_slots,
            "zero_traffic_slots": zero_traffic_slots,
            "zero_percentage": round(zero_percentage, 2),
            "longest_zero_run": longest_run,
            "longest_zero_minutes": longest_minutes,
            "run_start": (
                f"{longest_start // 12:02d}:"
                f"{(longest_start % 12) * 5:02d}"
                if longest_start is not None else ""
            )
        })

    results.sort(
        key=lambda x: (
            -x["longest_zero_run"],
            -x["zero_percentage"]
        )
    )

    fields = list(results[0].keys())

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    print("\n========== INTERVAL-LEVEL DIAGNOSTICS ==========")
    print("Eligible cells:", len(results))

    print(
        "Cells with at least 12 zero-traffic intervals:",
        sum(r["zero_traffic_slots"] >= 12 for r in results)
    )

    print(
        "Cells with at least 60 consecutive zero minutes:",
        sum(r["longest_zero_minutes"] >= 60 for r in results)
    )

    print("\n========== TOP 25 CANDIDATES ==========")

    print(
        f"{'CELL':<13} {'BASE':>5} {'MATCH':>6} "
        f"{'ZERO':>6} {'ZERO%':>7} {'LONGEST':>8} {'START':>7}"
    )

    for r in results[:25]:

        print(
            f"{r['cell_id']:<13} "
            f"{r['baseline_slots']:>5} "
            f"{r['matched_slots']:>6} "
            f"{r['zero_traffic_slots']:>6} "
            f"{r['zero_percentage']:>7.2f} "
            f"{r['longest_zero_minutes']:>7}m "
            f"{r['run_start']:>7}"
        )

    print("\nSaved:", OUTPUT_FILE)
    print("\nDIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
