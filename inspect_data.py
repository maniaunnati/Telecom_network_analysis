
import csv
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path("data")

FILES = [
    "kpi_5min.csv",
    "cells.csv",
    "maintenance.csv"
]


def inspect_file(filename):

    path = DATA_DIR / filename

    print("\n" + "=" * 60)
    print("FILE:", filename)
    print("=" * 60)

    if not path.exists():
        print("ERROR: File not found!")
        return

    with open(path, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        print("Columns:", reader.fieldnames)

        count = 0
        empty_values = defaultdict(int)
        samples = []

        first_ts = None
        last_ts = None
        previous_seq = None
        sequence_errors = 0
        unique_cells = set()

        for row in reader:

            count += 1

            if len(samples) < 3:
                samples.append(row)

            for column, value in row.items():
                if value is None or value.strip() == "":
                    empty_values[column] += 1

            if row.get("ts"):
                ts = row["ts"]
                first_ts = first_ts or ts
                last_ts = ts

            if row.get("cell_id"):
                unique_cells.add(row["cell_id"])

            if row.get("ingest_seq"):
                seq = int(row["ingest_seq"])

                if previous_seq is not None and seq <= previous_seq:
                    sequence_errors += 1

                previous_seq = seq

        print("Total rows:", count)
        print("Unique cells:", len(unique_cells))
        print("First timestamp:", first_ts)
        print("Last timestamp:", last_ts)
        print("Sequence order errors:", sequence_errors)
        print("Empty values:", dict(empty_values))

        print("\nFirst 3 records:")
        for sample in samples:
            print(sample)


for filename in FILES:
    inspect_file(filename)

print("\nDATA INSPECTION COMPLETED")
