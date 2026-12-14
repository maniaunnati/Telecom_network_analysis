
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "output" / "network.db"

TARGETS = [
    "MH2594-3",
    "MH6446-3",
    "MH3003-3",
    "MH1838-1"
]

UTC = timezone.utc
DAYS = ["2026-12-07", "2026-12-08"]
SLOTS = 288


def main():

    conn = sqlite3.connect(DB_FILE)

    placeholders = ",".join("?" for _ in TARGETS)

    cursor = conn.execute(f"""
        SELECT cell_id, ts, dl_bytes_total,
               prb_util, rrc_conn, drop_calls,
               call_attempts, avail_sec
        FROM readings
        WHERE cell_id IN ({placeholders})
        ORDER BY cell_id, ts
    """, TARGETS)

    data = {
        cell: {day: [None] * SLOTS for day in DAYS}
        for cell in TARGETS
    }

    previous_cell = None
    previous_counter = None
    previous_ts = None

    for row in cursor:

        cell, ts, counter, prb, rrc, drops, attempts, avail = row

        timestamp = datetime.fromisoformat(
            ts.replace("Z", "+00:00")
        )

        if cell != previous_cell:
            previous_cell = cell
            previous_counter = None
            previous_ts = None

        # Calculate traffic according to R3
        if previous_counter is None:
            traffic = 0
        elif counter >= previous_counter:
            traffic = counter - previous_counter
        else:
            traffic = counter

        valid = (
            previous_ts is not None
            and timestamp - previous_ts == timedelta(minutes=5)
        )

        day = timestamp.date().isoformat()

        if day in DAYS:

            slot = timestamp.hour * 12 + timestamp.minute // 5

            data[cell][day][slot] = {
                "traffic": traffic,
                "valid": valid,
                "avail": avail,
                "prb": prb,
                "rrc": rrc,
                "drops": drops,
                "attempts": attempts
            }

        previous_counter = counter
        previous_ts = timestamp

    conn.close()

    print("\n========== CANDIDATE VERIFICATION ==========")

    for cell in TARGETS:

        day1 = data[cell][DAYS[0]]
        day2 = data[cell][DAYS[1]]

        runs = []
        current_run = []

        for slot in range(SLOTS):

            old = day1[slot]
            new = day2[slot]

            qualifies = (
                old is not None
                and old["valid"]
                and old["traffic"] > 0
                and new is not None
                and new["valid"]
                and new["avail"] > 0
                and new["traffic"] == 0
            )

            if qualifies:
                current_run.append(slot)
            else:
                if current_run:
                    runs.append(current_run)
                current_run = []

        if current_run:
            runs.append(current_run)

        if not runs:
            print(f"\n{cell}: No qualifying run found")
            continue

        best = max(runs, key=len)

        start = datetime(
            2026, 12, 8, tzinfo=UTC
        ) + timedelta(minutes=best[0] * 5)

        end = start + timedelta(minutes=len(best) * 5)

        baseline = [day1[s] for s in best]
        current = [day2[s] for s in best]

        baseline_bytes = sum(x["traffic"] for x in baseline)
        current_bytes = sum(x["traffic"] for x in current)

        available_seconds = [x["avail"] for x in current]

        rrc_values = [x["rrc"] for x in current]
        attempt_values = [x["attempts"] for x in current]

        prb_values = [
            x["prb"] for x in current if x["prb"] is not None
        ]

        print(f"\nCell: {cell}")
        print("Zero-traffic duration:", len(best) * 5, "minutes")
        print("Start UTC:", start)
        print("End UTC:", end)

        print(
            "Day 1 traffic during window:",
            round(baseline_bytes / 1e9, 6), "GB"
        )

        print(
            "Day 2 traffic during window:",
            round(current_bytes / 1e9, 6), "GB"
        )

        print(
            "Minimum available seconds:",
            min(available_seconds)
        )

        print(
            "Average RRC connections:",
            round(sum(rrc_values) / len(rrc_values), 2)
        )

        print(
            "Total call attempts:",
            sum(attempt_values)
        )

        print(
            "Average raw PRB:",
            round(sum(prb_values) / len(prb_values), 4)
            if prb_values else "N/A"
        )

    print("\nVERIFICATION COMPLETED")


if __name__ == "__main__":
    main()
