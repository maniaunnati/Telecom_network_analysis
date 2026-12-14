
import csv
import sqlite3
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]

DB_FILE = ROOT / "output" / "network.db"
CELLS_FILE = ROOT / "data" / "cells.csv"

# -------------------------------------
# 1. Read cell information and vendors
# -------------------------------------

vendor_by_cell = {}

with open(CELLS_FILE, "r", encoding="utf-8-sig", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:
        vendor_by_cell[row["cell_id"]] = row["vendor"]


# -------------------------------------
# 2. Prepare calculations
# -------------------------------------

total_traffic_bytes = 0

previous_cell = None
previous_counter = None

vendor_stats = defaultdict(lambda: {
    "count": 0,
    "raw_sum": 0.0,
    "raw_min": float("inf"),
    "raw_max": float("-inf"),
    "below_equal_1": 0,
    "above_1": 0,
    "candidate_sum": 0.0,
    "invalid_candidate": 0
})


# -------------------------------------
# 3. Read clean readings in time order
# -------------------------------------

conn = sqlite3.connect(DB_FILE)

cursor = conn.execute("""
    SELECT cell_id, dl_bytes_total, prb_util
    FROM readings
    ORDER BY cell_id, ts
""")

clean_count = 0

for cell_id, counter, prb in cursor:

    clean_count += 1

    # Traffic calculation
    if cell_id != previous_cell:
        traffic = 0

    elif counter >= previous_counter:
        traffic = counter - previous_counter

    else:
        # Counter restarted
        traffic = counter

    total_traffic_bytes += traffic

    previous_cell = cell_id
    previous_counter = counter

    # PRB analysis
    if prb is not None:

        vendor = vendor_by_cell.get(cell_id, "UNKNOWN")

        stats = vendor_stats[vendor]

        stats["count"] += 1
        stats["raw_sum"] += prb

        stats["raw_min"] = min(stats["raw_min"], prb)
        stats["raw_max"] = max(stats["raw_max"], prb)

        if prb <= 1:
            stats["below_equal_1"] += 1
        else:
            stats["above_1"] += 1

        # Correct normalization based on actual dataset
        if vendor == "CHARLIE":
            normalized_prb = prb * 100
        else:
            normalized_prb = prb

        stats["candidate_sum"] += normalized_prb

        if not 0 <= normalized_prb <= 100:
            stats["invalid_candidate"] += 1


conn.close()


# -------------------------------------
# 4. Calculate final metrics
# -------------------------------------

total_traffic_gb = total_traffic_bytes / 1_000_000_000

total_prb_count = sum(
    s["count"] for s in vendor_stats.values()
)

total_normalized_prb = sum(
    s["candidate_sum"] for s in vendor_stats.values()
)

candidate_mean_prb = (
    total_normalized_prb / total_prb_count
    if total_prb_count else 0
)


# -------------------------------------
# 5. Display results
# -------------------------------------

print("\n========== NETWORK METRICS ==========")

print("Clean readings (A1):", clean_count)

print("Total traffic bytes:", total_traffic_bytes)

print("Total traffic GB (A2):", round(total_traffic_gb, 2))

print("Valid PRB readings:", total_prb_count)

print("\n========== PRB VENDOR ANALYSIS ==========")

for vendor, stats in sorted(vendor_stats.items()):

    count = stats["count"]

    raw_mean = stats["raw_sum"] / count if count else 0

    candidate_mean = (
        stats["candidate_sum"] / count if count else 0
    )

    print("\nVendor:", vendor)
    print("Readings:", count)
    print("Raw minimum:", stats["raw_min"])
    print("Raw maximum:", stats["raw_max"])
    print("Raw average:", round(raw_mean, 4))
    print("Values <= 1:", stats["below_equal_1"])
    print("Values > 1:", stats["above_1"])
    print("Candidate normalized average:", round(candidate_mean, 4))
    print("Values outside 0-100 after candidate conversion:",
          stats["invalid_candidate"])

print("\n========== PRB SUMMARY ==========")

print(
    "Candidate mean PRB based on dictionary:",
    round(candidate_mean_prb, 2), "%"
)

print("\nMETRICS CALCULATION COMPLETED")
