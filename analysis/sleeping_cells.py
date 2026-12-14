
import csv
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[1]

DB = ROOT / "output" / "network.db"
CELLS = ROOT / "data" / "cells.csv"

EVIDENCE = ROOT / "output" / "sleeping_cell_evidence.csv"
SUSPECTS = ROOT / "output" / "sleeping_suspects.csv"

DAY1 = "2026-12-07"
DAY2 = "2026-12-08"

SLOTS = 288
MIN_BASELINE = 12
MIN_ZERO_RUN = 12

UTC = timezone.utc


def main():

    # Load cell information
    with open(CELLS, encoding="utf-8-sig", newline="") as f:
        cell_info = {
            r["cell_id"]: r for r in csv.DictReader(f)
        }

    data = {
        cell: {
            DAY1: [None] * SLOTS,
            DAY2: [None] * SLOTS
        }
        for cell in cell_info
    }

    conn = sqlite3.connect(DB)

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

        if day in (DAY1, DAY2):

            slot = timestamp.hour * 12 + timestamp.minute // 5

            data[cell][day][slot] = {
                "traffic": traffic,
                "available": avail > 0,
                "avail_sec": avail,
                "valid": valid
            }

        previous_counter = counter
        previous_ts = timestamp

    conn.close()

    results = []

    for cell, info in cell_info.items():

        decommissioned = info["decommissioned_at"].strip()

        if decommissioned:
            dt = datetime.fromisoformat(
                decommissioned.replace("Z", "+00:00")
            )

            if dt < datetime(2026, 12, 9, tzinfo=UTC):
                continue

        old = data[cell][DAY1]
        new = data[cell][DAY2]

        baseline_slots = sum(
            r is not None and r["valid"] and r["traffic"] > 0
            for r in old
        )

        current_run = []
        longest_run = []

        matched = 0

        for slot in range(SLOTS):

            a = old[slot]
            b = new[slot]

            if (
                a is not None and a["valid"]
                and a["traffic"] > 0
                and b is not None and b["valid"]
                and b["available"]
            ):
                matched += 1
                qualifies = b["traffic"] == 0
            else:
                qualifies = False

            if qualifies:
                current_run.append(slot)
            else:
                if len(current_run) > len(longest_run):
                    longest_run = current_run
                current_run = []

        if len(current_run) > len(longest_run):
            longest_run = current_run

        longest_minutes = len(longest_run) * 5

        baseline_gb = (
            sum(old[s]["traffic"] for s in longest_run) / 1e9
            if longest_run else 0
        )

        day2_gb = (
            sum(new[s]["traffic"] for s in longest_run) / 1e9
            if longest_run else 0
        )

        coverage = (
            matched / baseline_slots * 100
            if baseline_slots else 0
        )

        suspect = (
            baseline_slots >= MIN_BASELINE
            and coverage >= 80
            and len(longest_run) >= MIN_ZERO_RUN
        )

        start = None
        end = None

        if longest_run:
            start = (
                datetime(2026, 12, 8, tzinfo=UTC)
                + timedelta(minutes=longest_run[0] * 5)
            )
            end = start + timedelta(minutes=longest_minutes)

        results.append({
            "cell_id": cell,
            "site_id": info["site_id"],
            "vendor": info["vendor"],
            "baseline_active_slots": baseline_slots,
            "matched_slots": matched,
            "coverage_pct": round(coverage, 2),
            "longest_zero_minutes": longest_minutes,
            "start_utc": start.isoformat() if start else "",
            "end_utc": end.isoformat() if end else "",
            "day1_traffic_gb": round(baseline_gb, 6),
            "day2_traffic_gb": round(day2_gb, 6),
            "suspect": suspect
        })

    fields = list(results[0].keys())

    for path, rows in [
        (EVIDENCE, results),
        (SUSPECTS, [r for r in results if r["suspect"]])
    ]:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    suspects = sorted(
        r["cell_id"] for r in results if r["suspect"]
    )

    print("\n========== FINAL SLEEPING CELL RESULTS ==========")
    print("Eligible cells:", len(results))
    print("Sleeping-cell suspects:", len(suspects))

    for cell in suspects:
        print(cell)

    print("\nA5 ANSWER:")
    print(", ".join(suspects) if suspects else "No suspects")

    print("\nEvidence:", EVIDENCE)
    print("Suspects:", SUSPECTS)


if __name__ == "__main__":
    main()
