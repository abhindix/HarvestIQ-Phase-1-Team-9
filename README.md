# HarvestIQ Phase 1 - Panchganga Gul Adat

Jaggery auction, commission, and receivables analytics for **Shahu Market Yard, Kolhapur** covering **December 2025 - November 2026** (Release 1.0, Logic-Veda Team 9).

> **Project Status:** Proposed design (`docs/design.md`) awaiting written client sign-off from the client before finalizing the full build and findings report.

---

## 1. Project Overview

This repository processes 12 monthly client auction files (`PGA_gul_2025_12.csv` - `PGA_gul_2026_11.csv`, 4,254 raw rows total) together with daily public Gur/Jaggery market prices to deliver partner-facing analytics across **R1–R20**:

* **R12 - Price Fairness:** Auction rate vs. public yard benchmark (Cube & Rawa only; Powder excluded).
* **R13 - Commission & Hamali:** Earnings by pack, grade, month, and own-sale flag.
* **R14 / R16 / R17 - Trader Dues & Financing Cost:** Payment delay in days, outstanding dues (both matched FIFO and direct `vikri` trader ledger), and 11% annual early payout interest.
* **R15 - Arrivals:** Monthly farmer `aavak` arrivals by village and quantity (qtl).
* **Powder Summary:** Tracked separately without an Agmarknet benchmark (`DEC-005`).

---

## 2. Repository Structure

```text
├── dashboard/
│   └── app.py                  # Streamlit partner operations dashboard
├── data/
│   ├── raw/                    # Client CSV/XLSX & public price CSVs (git-ignored)
│   └── clean/                  # Clean Parquet, DuckDB warehouse, logs (generated)
├── docs/
│   ├── design.md               # Pre-approval design document
│   ├── decision_log.md         # Business rules, client confirmations & assumptions
│   ├── data_quality_note.md    # Row reconciliation & data caveats template
│   ├── findings_report.md      # Client-facing findings report template
│   └── release_note.md         # Release 1.0 summary template
├── metrics/
│   └── build_metrics.py        # Single source of truth for R12–R17 & Powder tables
├── pipeline/
│   ├── ingest.py               # Read-only ingestion, cleaning & PII masking
│   ├── validate.py             # Pandera schema, PII & reconciliation checks
│   ├── load_public_prices.py   # Public market price loader
│   └── run_with_log.py         # Single-command logged pipeline runner
├── sql/
│   ├── 01_dimensions.sql       # Calendar, pack, grade, farmer, trader dims
│   ├── 02_facts.sql            # fct_auctions & fct_public_prices
│   ├── 03_fifo_matching.sql    # Farmer-to-trader matching mart
│   └── 04_price_comparison.sql # Non-Powder benchmark & separate Powder marts
├── tests/                      # Automated pytest checks
├── Dockerfile                  # Container build for portable deployment
└── requirements.txt            # Python dependencies
```

---

## 3. Data & Privacy Rules

* **Raw files are never stored in Git or Docker images** and never modified in place.
* **Row Accounting:** Every monthly file reconciles as `Raw Rows = Loaded + Loaded with Correction + Quarantined`.
* **Privacy (`DEC-001`):** `PARTY_NAME` and `MOBILE` are replaced with deterministic anonymous surrogate codes (`FRM-*`, `TRD-*`). Validation blocks forbidden PII columns from clean outputs.
* **Confirmed Business Rules:**
  * Blank commission defaults to **3%** (`DEC-003`).
  * Matching uses **same date, pack, grade, and quantity**, taking the **oldest unmatched row** on ties (`DEC-004`).
  * **Powder** is excluded from Agmarknet comparisons (`DEC-005`).
  * Blank hamali is treated as **0** (`DEC-006`).
  * Dates are parsed **day-first** (`DD/MM/YYYY`, `DEC-008`).
  * Local synonyms: `Pivla = No. 1`, `Kala = No. 3`, `Ghan = Cube`, `Bucket = Rawa`, `Pavdar = Powder`.
* **Public Market Proxy (`DEC-011`):** **Sangli APMC** is proposed as the regional benchmark proxy for Kolhapur APMC (pending written client approval) because Kolhapur Gur records are unavailable for Dec 2025 - Nov 2026.

---

## 4. How to Run (Testing, Other Laptop/Desktop & Mobile)

### A. Single Machine (Local Testing)

1. Place the 12 monthly client files and the public market price CSV in `data/raw/`.
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Run the full logged pipeline (ingest → validate → public prices → DuckDB SQL → metrics → tests):
   ```powershell
   python pipeline/run_with_log.py
   ```
4. Launch the Streamlit dashboard:
   ```powershell
   streamlit run dashboard/app.py
   ```
5. Open `http://localhost:8501` in your browser.

---

### B. Another Laptop, Desktop, or Mobile (Same Wi-Fi via Docker)

1. **Build and run the Docker container** (binding to `0.0.0.0` on port `8501`):
   ```powershell
   docker build -t harvestiq:v1 .
   docker run -p 8501:8501 harvestiq:v1 `
     streamlit run dashboard/app.py --server.port=8501 --server.address=0.0.0.0 --server.headless=true
   ```
2. **Find the host machine's Wi-Fi IP address** (PowerShell):
   ```powershell
   ipconfig
   ```
   Copy the **IPv4 Address** under your active Wi-Fi adapter (for example, `192.168.1.42`).
3. **Allow port `8501` through Windows Firewall** (run PowerShell as Administrator once if needed):
   ```powershell
   New-NetFirewallRule -DisplayName "Streamlit 8501" -Direction Inbound -Protocol TCP -LocalPort 8501 -Action Allow
   ```
4. **Open on any phone, tablet, laptop, or desktop on the same Wi-Fi:**
   ```text
   http://<YOUR-IPV4-ADDRESS>:8501
   ```

---

### C. Anywhere Over the Internet (Client Demo on Laptop or Mobile Data)

* **Option 1 - Render (Docker Web Service):**
  1. Push your repo (with `Dockerfile`, `dashboard/app.py`, and **anonymized** `data/clean/harvestiq.duckdb` - **never** `data/raw/`) to GitHub.
  2. Create a new **Web Service** on Render, select **Docker**, and set port `8501`.
  3. Share the generated `https://<your-app>.onrender.com` URL.
* **Option 2 - Streamlit Community Cloud (No Docker):**
  1. Connect the GitHub repo at `share.streamlit.io`.
  2. Set the main file path to `dashboard/app.py` and deploy.

---

## 5. Approval & Sign-Off Gate

Full build completion, final 12-month numbers in `docs/findings_report.md`, and the `v1.0.0` release tag are gated on written approval of `docs/design.md` (including the **Sangli APMC proxy** and **Grade 1/2/3 → Max/Modal/Min** mapping) by **the client**.
