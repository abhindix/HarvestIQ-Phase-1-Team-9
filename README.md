# Panchganga Gul Adat — Auction & Commission Analytics (Release 1.0)

Analytics pipeline and operations dashboard for Panchganga Gul Adat (Shahu Market Yard, Kolhapur), covering twelve months of jaggery (*gur*) auctions (December 2025 – November 2026) benchmarked against Kolhapur APMC daily prices from Agmarknet.

## Stack
- **Language:** Python 3.11+
- **Warehouse:** DuckDB over Parquet
- **Cleaning & Analysis:** pandas / Polars
- **Validation & Quarantine:** Pandera
- **Dashboard:** Streamlit
- **Automation & CI:** Makefile, pytest, GitHub Actions

## Repository Structure
```text
├── .github/workflows/ci.yml   # Runs pytest on every push/PR
├── dashboard/                 # Streamlit operations dashboard
├── data/
│   ├── raw/                   # Client monthly exports & Agmarknet CSVs (Git-ignored)
│   ├── clean/                 # Validated Parquet tables (Git-ignored)
│   └── quarantine/            # Rejected / test / duplicate rows with reasons (Git-ignored)
├── metrics/                   # Single source of truth for metric definitions
├── notebooks/                 # Exploration only
├── pipeline/                  # ingest.py and validate.py
├── sql/                       # Warehouse tables (facts, dimensions, hourly/daily marts)
├── tests/                     # pytest suite (including row count reconciliation)
├── Makefile
├── README.md
└── requirements.txt

# HarvestIQ Phase 1

A lightweight data ingestion, validation, and dashboard project.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Commands

```powershell
make ingest
make validate
make dashboard
make test
```

Place source CSV or Parquet files in `data/raw/`. Validated data is written to `data/clean/`; rejected data is written to `data/quarantine/`. These directories are intentionally excluded from Git.

## Security

Do not commit credentials or data exports. Copy secrets into a local `.env` file and keep `.env` out of version control.
