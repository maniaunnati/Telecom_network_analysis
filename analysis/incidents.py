
import csv
import sqlite3

from pathlib import Path
from datetime import datetime, timedelta, timezone


# ---------------------------------------
# 1. File paths and timezone definitions
# ---------------------------------------

ROOT = Path(__file__).resolve().parents[1]

DB_FILE = ROOT / "output" / "network.db"
CELLS_FILE = ROOT / "data" / "cells.csv"
MAINTENANCE_FILE = ROOT / "data" / "maintenance.csv"
OUTPUT_FILE = ROOT / "output" / "incidents.csv"

UTC = timezone.utc
IST = timezone(timedelta(hours=5, minutes=30))


# ---------------------------------------
# 2. Convert timestamps
# ---------------------------------------

def parse_utc(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def parse_ist(value):
    dt = datetime.strptime(
        value, "%Y-%m-%d %H:%M"
    )

    return dt.replace(
        tzinfo=IST
    ).astimezone(UTC)


# ---------------------------------------
# 3. Load cell-to-site information
# ---------------------------------------

def load_cells():

    cell_to_site = {}

    with open(CELLS_FILE, encoding="utf-8-sig", newline="") as file:

        for row in csv.DictReader(file):

            cell_to_site[row["cell_id"]] = row["site_id"]

    return cell_to_site


# ---------------------------------------
# 4. Load maintenance windows
# ---------------------------------------

def load_maintenance():

    windows = {}

    with open(MAINTENANCE_FILE, encoding="utf-8-sig", newline="") as file:

        for row in csv.DictReader(file):

            site = row["site_id"]

            start = parse_ist(row["start_ist"])
            end = parse_ist(row["end_ist"])

            windows.setdefault(site, []).append(
                (start, end)
            )

    return windows


# ---------------------------------------
# 5. Detect incidents for individual cells
# ---------------------------------------

def detect_cell_incidents(conn, cell_to_site):

    cursor = conn.execute("""
        SELECT cell_id, ts, avail_sec
        FROM readings
        ORDER BY cell_id, ts
    """)

    incidents = []

    current_cell = None

    run_start = None
    run_last = None
    run_count = 0

    single_down_runs = 0

    def finish_run(cell_id):

        nonlocal run_count, single_down_runs

        if run_count >= 3:

            incidents.append({
                "site_id": cell_to_site[cell_id],
                "cell_id": cell_id,
                "start": run_start,
                "end": run_last + timedelta(minutes=5)
            })

        elif run_count == 1:
            single_down_runs += 1

    for cell_id, ts, avail_sec in cursor:

        timestamp = parse_utc(ts)

        # New cell: finish the previous cell's down sequence
        if cell_id != current_cell:

            if current_cell is not None:
                finish_run(current_cell)

            current_cell = cell_id
            run_start = None
            run_last = None
            run_count = 0

        if avail_sec == 0:

            if (
                run_count > 0
                and timestamp == run_last + timedelta(minutes=5)
            ):
                # Consecutive down interval
                run_last = timestamp
                run_count += 1

            else:
                # Gap or new down sequence
                finish_run(cell_id)

                run_start = timestamp
                run_last = timestamp
                run_count = 1

        else:

            # Available reading breaks a down sequence
            finish_run(cell_id)

            run_start = None
            run_last = None
            run_count = 0

    # Finish final cell's sequence
    if current_cell is not None:
        finish_run(current_cell)

    return incidents, single_down_runs


# ---------------------------------------
# 6. Merge overlapping incidents by site
# ---------------------------------------

def merge_site_incidents(incidents):

    incidents.sort(
        key=lambda x: (
            x["site_id"],
            x["start"],
            x["end"]
        )
    )

    merged = []

    for event in incidents:

        # New site incident
        if (
            not merged
            or merged[-1]["site_id"] != event["site_id"]
            or event["start"] >= merged[-1]["end"]
        ):

            merged.append({
                "site_id": event["site_id"],
                "start": event["start"],
                "end": event["end"],
                "cells": {event["cell_id"]},
                "cell_incidents": 1
            })

        else:

            # Same-site incidents overlap
            current = merged[-1]

            current["end"] = max(
                current["end"],
                event["end"]
            )

            current["cells"].add(event["cell_id"])

            current["cell_incidents"] += 1

    return merged


# ---------------------------------------
# 7. Classify planned and unplanned
# ---------------------------------------

def classify_incidents(incidents, maintenance):

    for incident in incidents:

        site = incident["site_id"]

        is_planned = False

        for start, end in maintenance.get(site, []):

            if (
                start <= incident["start"]
                and incident["end"] <= end
            ):
                is_planned = True
                break

        incident["status"] = (
            "PLANNED" if is_planned else "UNPLANNED"
        )

    return incidents


# ---------------------------------------
# 8. Save results to CSV
# ---------------------------------------

def save_results(incidents):

    OUTPUT_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    fields = [
        "incident_id",
        "site_id",
        "start_utc",
        "end_utc",
        "duration_minutes",
        "cells",
        "cell_incidents",
        "status"
    ]

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()

        for number, event in enumerate(incidents, start=1):

            duration = (
                event["end"] - event["start"]
            ).total_seconds() / 60

            writer.writerow({
                "incident_id": number,
                "site_id": event["site_id"],
                "start_utc": event["start"].isoformat(),
                "end_utc": event["end"].isoformat(),
                "duration_minutes": int(duration),
                "cells": ",".join(sorted(event["cells"])),
                "cell_incidents": event["cell_incidents"],
                "status": event["status"]
            })


# ---------------------------------------
# 9. Main program
# ---------------------------------------

def main():

    conn = sqlite3.connect(DB_FILE)

    try:

        cell_to_site = load_cells()
        maintenance = load_maintenance()

        cell_incidents, single_down_runs = detect_cell_incidents(
            conn, cell_to_site
        )

    finally:
        conn.close()

    site_incidents = merge_site_incidents(
        cell_incidents
    )

    site_incidents = classify_incidents(
        site_incidents, maintenance
    )

    planned = sum(
        x["status"] == "PLANNED"
        for x in site_incidents
    )

    unplanned = sum(
        x["status"] == "UNPLANNED"
        for x in site_incidents
    )

    print("\n========== INCIDENT RESULTS ==========")

    print("Individual cell incidents:", len(cell_incidents))
    print("Single down runs ignored:", single_down_runs)
    print("Merged site incidents:", len(site_incidents))

    print("Planned incidents:", planned)
    print("Unplanned incidents (A3):", unplanned)

    print("\n========== INCIDENT DETAILS ==========")

    for number, event in enumerate(site_incidents, start=1):

        duration = (
            event["end"] - event["start"]
        ).total_seconds() / 60

        print(
            f"{number}. Site: {event['site_id']} | "
            f"Cells: {', '.join(sorted(event['cells']))} | "
            f"Start: {event['start']} | "
            f"End: {event['end']} | "
            f"Duration: {duration:.0f} min | "
            f"Status: {event['status']}"
        )

    save_results(site_incidents)

    print("\nSaved incident report:", OUTPUT_FILE)
    print("\nINCIDENT DETECTION COMPLETED")


if __name__ == "__main__":
    main()
