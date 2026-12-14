
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "output" / "network.db"


def main():

    conn = sqlite3.connect(DB_FILE)

    cursor = conn.execute("""
        SELECT cell_id, ts, dl_bytes_total
        FROM readings
        ORDER BY cell_id, ts
    """)

    total_bytes = 0
    previous_cell = None
    previous_counter = None

    for cell_id, timestamp, counter in cursor:

        if cell_id != previous_cell:
            traffic = 0

        elif counter >= previous_counter:
            traffic = counter - previous_counter

        else:
            # Counter restarted
            traffic = counter

        total_bytes += traffic

        previous_cell = cell_id
        previous_counter = counter

    conn.close()

    traffic_gb = total_bytes / 1_000_000_000

    print("\n========== CHANGE REQUEST A6 ==========")
    print("Updated total traffic bytes:", total_bytes)
    print("A6 - Total traffic after change:", f"{traffic_gb:.2f} GB")
    print("=======================================")


if __name__ == "__main__":
    main()
