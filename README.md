DGP1.eyJ2IjoxLCJyIjoiMjMzMDQxIiwibiI6IlVubmF0aSBNYW5pYSIsInMiOjE3OTcyMjY5OTI3ODYsImEiOnsiYTEiOiIyNzI4NzUiLCJhMiI6IjY5MjMyLjE3IiwiYTQiOiI0Mi4xMiIsImEzIjoiMjIiLCJhNSI6Ik1IMTgzOC0xLCBNSDI1OTQtMywgTUgzMDAzLTMsIE1INjQ0Ni0zIiwiYTYiOiI2OTIzNS4yMCIsImE3IjoiMTkifSwidCI6eyJhMSI6WzMyMjE0MzMsMzIyMTQzM10sImEyIjpbMzcyNTY3OCw3NDA0MTcxXSwiYTQiOlszNzMzOTQ2LDc0MDkxMDVdLCJhMyI6WzM5NjQ4MjYsMzk2NDgyNl0sImE1IjpbNTQxNjg2Myw4NzMwODkxXSwiYTYiOls4NzQyNzU5LDg3NDkwMDddLCJhNyI6Wzg3NTI3MDgsODc1MzMwN119LCJjciI6NzcyODA3NiwiZyI6ODc5MTk4NX0.1md0oku

# Telecom Network Analysis – NOC Dashboard

## Project Overview

A Python-based telecom network monitoring and analysis system that processes 48 hours of KPI readings from 480 network cells.

The system identifies network incidents, calculates total traffic, detects suspicious sleeping cells and displays network health through a web dashboard.

## Technologies Used

- Python 3.11
- SQLite
- Python CSV module
- Multiprocessing (`concurrent.futures`)
- HTML, CSS and JavaScript
- REST-style JSON API
- Git and GitHub

## Project Features

### 1. Streaming Data Pipeline
- Reads KPI CSV data in batches instead of loading the entire file into memory.
- Uses multiple worker processes.
- Removes duplicate readings using the highest `ingest_seq`.
- Stores cleaned readings in SQLite.
- Supports incremental late-data processing.

### 2. Traffic Analysis
- Calculates traffic using cumulative downlink counters.
- Handles counter resets.
- Calculates total traffic in GB.
- Calculates mean PRB utilisation.

### 3. Incident Detection
- Detects consecutive cell downtime.
- Merges overlapping incidents belonging to the same site.
- Classifies incidents as planned or unplanned.
- Converts IST maintenance timestamps into UTC.

### 4. Sleeping Cell Detection
- Compares corresponding Day 1 and Day 2 traffic intervals.
- Checks cell availability.
- Identifies sustained zero-traffic periods.
- Provides evidence for suspicious cells.

### 5. NOC Dashboard
- Network performance summary.
- Cell availability heatmap.
- Planned and unplanned incident table.
- Sleeping-cell suspects and evidence.
- JSON API responses containing `handover_ref: NOC-1798`.

## Dataset and Data Dictionary Finding

The supplied data dictionary incorrectly described PRB utilisation formats.

Actual dataset inspection showed:

- ALPHA sends percentage values.
- BRAVO sends percentage values.
- CHARLIE sends ratios between 0 and 1.

Therefore, CHARLIE values are multiplied by 100, while ALPHA and BRAVO values are retained as percentages.

Empty PRB readings are excluded from the mean calculation.

## Change Request Implementation

The change request introduced readings arriving more than two hours late and changed the incident requirement from two to three consecutive down intervals.

The original database was rebuilt and the late file was processed incrementally.

Results:
- 102 late readings processed.
- 72 new readings inserted.
- 30 existing readings replaced.
- Duplicate resolution continued using the highest `ingest_seq`.
- Incident detection updated to require three consecutive down intervals.

## Final Results

| Metric | Result |
|---|---:|
| Original clean readings (A1) | 272,875 |
| Original total traffic (A2) | 69,232.17 GB |
| Original unplanned incidents (A3) | 22 |
| Mean PRB (A4) | 42.12% |
| Sleeping cells (A5) | 4 |
| Updated traffic (A6) | 69,235.20 GB |
| Updated unplanned incidents (A7) | 19 |

Sleeping-cell suspects:

- MH1838-1
- MH2594-3
- MH3003-3
- MH6446-3

## Performance Benchmark

Processing speed measured using the original KPI feed:

| Workers | Rows Processed | Time | Throughput |
|---|---:|---:|---:|
| 1 | 278,466 | 3.397 sec | 81,963.33 rows/sec |
| 4 | 278,466 | 3.677 sec | 75,737.93 rows/sec |

Four-worker processing was slightly slower in this measurement due to multiprocessing and database-writing overhead.

## Installation and Execution

### Requirements

- Python 3.11 or later
- Git

The application uses Python standard-library modules and does not require external Python packages.

### 1. Clone the repository

```bash
git clone https://github.com/maniaunnati/Telecom_network_analysis.git
cd Telecom_network_analysis
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Add dataset files

Download your assignment-specific files and place them inside the `data/` directory:

```text
data/
    kpi_5min.csv
    cells.csv
    maintenance.csv
```

For the change request, also add:

```text
    kpi_late.csv
```

These personalized files are excluded from GitHub.

### 4. Inspect the dataset

```powershell
python inspect_data.py
```

### 5. Run the pipeline and benchmark

```powershell
python pipeline/build_database.py --workers 1
python pipeline/build_database.py --workers 4
```

Each run rebuilds the database. The four-worker run leaves the latest database available.

### 6. Run the analysis

```powershell
python analysis/calculate_metrics.py
python analysis/incidents.py
python analysis/diagnose_sleeping_intervals.py
python analysis/sleeping_cells.py
```

For the original incident result, the minimum consecutive down intervals is two. The final source implements the updated three-interval change-request rule.

### 7. Apply the late-data change request

```powershell
python pipeline/apply_late.py
python analysis/calculate_after_change.py
python analysis/incidents.py
```

### 8. Start the dashboard

```powershell
python app.py
```

Open:

http://127.0.0.1:8000

## API Endpoints

| Endpoint | Description |
|---|---|
| `/api/summary` | Network summary |
| `/api/incidents` | Incident details |
| `/api/sleeping-cells` | Sleeping-cell suspects |
| `/api/heatmap` | Cell availability readings |

Every JSON API response includes the top-level `handover_ref` field with value `NOC-1798`.

## Scope and Limitations

- The pipeline processes finite CSV feeds in batches rather than connecting to a production live message collector.
- SQLite is used for local persistent storage.
- The dashboard runs locally and does not use cloud deployment.
- Advanced filtering, authentication and detailed geographic mapping were not implemented.
- The sleeping-cell detector uses evidence-based thresholds selected for this dataset.

## Repository

https://github.com/maniaunnati/Telecom_network_analysis