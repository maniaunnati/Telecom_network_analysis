
import csv
import json
import sqlite3

from pathlib import Path
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DB = ROOT / "output" / "network.db"
CELLS = ROOT / "data" / "cells.csv"
INCIDENTS = ROOT / "output" / "incidents.csv"
SLEEPING = ROOT / "output" / "interval_sleeping_diagnostics.csv"
HTML = ROOT / "frontend" / "index.html"

HANDOVER_REF = "NOC-1798"


def read_csv(path):
    if not path.exists():
        return []

    with open(path, encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def get_summary():

    cells = read_csv(CELLS)
    vendor_map = {r["cell_id"]: r["vendor"] for r in cells}

    conn = sqlite3.connect(DB)

    count = conn.execute(
        "SELECT COUNT(*) FROM readings"
    ).fetchone()[0]

    cursor = conn.execute("""
        SELECT cell_id, dl_bytes_total, prb_util
        FROM readings
        ORDER BY cell_id, ts
    """)

    total_bytes = 0
    previous_cell = None
    previous_counter = None

    prb_sum = 0.0
    prb_count = 0

    for cell, counter, prb in cursor:

        if cell != previous_cell:
            traffic = 0
        elif counter >= previous_counter:
            traffic = counter - previous_counter
        else:
            traffic = counter

        total_bytes += traffic

        previous_cell = cell
        previous_counter = counter

        if prb is not None:
            value = float(prb)

            if vendor_map.get(cell) == "CHARLIE":
                value *= 100

            prb_sum += value
            prb_count += 1

    conn.close()

    incidents = read_csv(INCIDENTS)
    suspects = get_sleeping()

    unplanned = sum(
        r["status"] == "UNPLANNED" for r in incidents
    )

    planned = sum(
        r["status"] == "PLANNED" for r in incidents
    )

    return {
        "total_cells": len(cells),
        "clean_readings": count,
        "total_traffic_gb": round(total_bytes / 1e9, 2),
        "mean_prb": round(prb_sum / prb_count, 2) if prb_count else 0,
        "total_incidents": len(incidents),
        "planned_incidents": planned,
        "unplanned_incidents": unplanned,
        "sleeping_cells": len(suspects)
    }


def get_sleeping():

    rows = read_csv(SLEEPING)
    suspects = []

    for r in rows:

        baseline = int(r["baseline_slots"])
        matched = int(r["matched_slots"])
        duration = int(r["longest_zero_minutes"])

        coverage = matched / baseline if baseline else 0

        if (
            baseline >= 12
            and coverage >= 0.80
            and duration >= 60
        ):
            suspects.append({
                "cell_id": r["cell_id"],
                "site_id": r["site_id"],
                "vendor": r["vendor"],
                "baseline_slots": baseline,
                "matched_slots": matched,
                "zero_minutes": duration,
                "start_time_utc": r["run_start"]
            })

    return sorted(
        suspects,
        key=lambda x: x["zero_minutes"],
        reverse=True
    )


def get_heatmap():

    conn = sqlite3.connect(DB)

    rows = conn.execute("""
        SELECT cell_id, ts, avail_sec
        FROM readings
        ORDER BY cell_id, ts
    """).fetchall()

    conn.close()

    start = datetime(2026, 12, 7, tzinfo=timezone.utc)

    cells = {}

    for cell, ts, availability in rows:

        timestamp = datetime.fromisoformat(
            ts.replace("Z", "+00:00")
        )

        slot = int(
            (timestamp - start).total_seconds() // 300
        )

        if not 0 <= slot < 576:
            continue

        if cell not in cells:
            cells[cell] = ["2"] * 576

        cells[cell][slot] = (
            "1" if availability == 0 else "0"
        )

    return [
        {"cell_id": cell, "slots": "".join(slots)}
        for cell, slots in sorted(cells.items())
    ]


class DashboardHandler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):

        # Every JSON response contains the required reference.
        payload = {
            "handover_ref": HANDOVER_REF,
            "data": data
        }

        body = json.dumps(payload).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):

        path = urlparse(self.path).path

        try:

            if path == "/":

                if not HTML.exists():
                    self.send_json({"error": "Dashboard HTML missing"}, 404)
                    return

                body = HTML.read_bytes()

                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/summary":
                self.send_json(get_summary())
                return

            if path == "/api/incidents":
                self.send_json(read_csv(INCIDENTS))
                return

            if path == "/api/sleeping-cells":
                self.send_json(get_sleeping())
                return

            if path == "/api/heatmap":
                self.send_json(get_heatmap())
                return

            self.send_json({"error": "Endpoint not found"}, 404)

        except Exception as error:

            self.send_json({"error": str(error)}, 500)

    def log_message(self, format, *args):
        print(format % args)


if __name__ == "__main__":

    server = ThreadingHTTPServer(
        ("127.0.0.1", 8000),
        DashboardHandler
    )

    print("Telecom NOC Dashboard running")
    print("Open: http://127.0.0.1:8000")
    print("Handover reference:", HANDOVER_REF)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
        server.server_close()

