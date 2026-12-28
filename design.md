# Design Document - HarvestIQ Phase 1 (Panchganga Gul Adat)

**Prepared by:** Suraj Kumar (Logic-Veda Team 9)  
**Additional Design Details by:** Abhinav Dixit (Logic-Veda Team 9)    
**Date:** 26 December 2026  
**Project:** Jaggery Auction & Commission Analytics (Release 1.0)  
**Market:** Shahu Market Yard, Kolhapur (Dec 2025 - Nov 2026)  
**Build Gate Status:** **HELD AT FIRST SLICE** - No build will proceed past the first slice until explicit written approval is received from the client.

---

**Last Updated:** 28 December 2026  

---

## 1. Data Flow
- **Client Input Files:** Twelve monthly auction files (`PGA_gul_2025_12.csv` through `PGA_gul_2026_11.csv`, **4,254 raw rows total**) stored locally outside Git. Raw columns include: `TXN_NO`, `TXN_DATE`, `TYPE`, `PARTY_CODE`, `PARTY_NAME`, `MOBILE`, `VILLAGE`, `VARIETY`, `GRADE`, `QTY`, `UNIT`, `RATE`, `AMOUNT`, `MARKET`, `PAY_DATE`, `REMARKS`, `COMMISSION`, and `HAMALI`.
- **Public Market Data:**
  - **Source URL:** `https://agmarknet.gov.in/daily-price-and-arrival-report`
  - **Download Date:** 28 December 2026
  - **Raw File:** `Daily Price Arrival Report-27-12-2025 to 26-12-2026 for Maharashtra.csv`
  - **Coverage & Rows:** `2025-12-27` to `2026-12-26` (**223 unique daily rows**, 0 duplicate dates) for **`APMC Sangli`** (Maharashtra), `Gur(Jaggery)` (`Other` / `Local`).
  - **Units:** Prices in **`Rs./Quintal`** (`Min Price`, `Max Price`, `Modal Price`); Arrivals in **`Metric Tonnes`** (`Arrival Quantity`).
  - **Proxy Assumption (`DEC-011`):** Because Kolhapur APMC Gur records are unavailable for Dec 2025 - Nov 2026, **Sangli APMC is used as a proxy for Kolhapur APMC**. This is explicitly recorded in `docs/decision_log.md` as an **assumption, not yet agreed** by the client, and **every row** in `fct_public_prices` / `public_prices_clean.parquet` carries this proxy label.
- **Cleaning & Standardization Steps:**
  - Parse mixed day-first date formats (`DD/MM/YYYY`, `DD-MM-YY`, etc.) to `YYYY-MM-DD`, so `04/05/2026` is treated as 4 May 2026 (`DEC-008`).
  - Convert all weights to quintals (`1 box` or `1 rawa` = `30 kg` = `0.30 qtl`; `1 kg` = `0.01 qtl`).
  - Standardize rates to per-quintal (rates below `200` treated as per-kg and multiplied by `100`).
  - Default blank `COMMISSION` to **3%** (`DEC-003`).
  - Treat blank `HAMALI` as `0`, and record the unit assumption for bare-number `HAMALI` values in `docs/decision_log.md` (`DEC-006`).
  - Map local variety/grade synonyms using only the confirmed list: `Pivla = No. 1`, `Kala = No. 3`, `Ghan = Cube`, `Bucket = Rawa`, `Pavdar = Powder`. (Unmapped BRD variants-`Ravva`, `Granule`, `Best`, `Medium`, `Dark`-are currently quarantined pending sign-off on expanding the maps.)
  - Flag own-sales using configured keyword markers recorded in `docs/decision_log.md` (`DEC-007`).
  - **Privacy (`DEC-001`):** Drop all personal contact fields (`PARTY_NAME`, `MOBILE`) during ingestion so zero personal names or phone numbers appear in clean tables, logs, Git, Docker, or dashboards. Retain the client's existing `PARTY_CODE` directly so the client can identify farmers and traders in their own ledger without needing a separate lookup file.
  - **Blank `PARTY_CODE` Rows (`DEC-012`):** All **185 rows with blank `PARTY_CODE` stay in quarantine** until the client decides. They are **not** assigned to `UNKNOWN`.
  - Separate duplicate rows, test entries (using markers logged in `DEC-009`), blank `PARTY_CODE` rows, and invalid/unmapped records into `dq_quarantine_log` (`data/clean/quarantine.csv`) with explicit reasons.
- **Target Outputs:** Clean Parquet files, a DuckDB analytical warehouse (`data/clean/harvestiq.duckdb`), a partner-facing Streamlit dashboard, a Data Quality Note, and a Findings Report.

---

## 2. Tables Structure (DuckDB & Parquet)

### Main Fact Tables
1. **`fct_auctions`** (One row per clean auction entry; backed by `auctions_clean.parquet`)
   - `txn_no`, `txn_date`, `year_month`, `txn_type` (`aavak` / `vikri`), `party_code` (client's existing `PARTY_CODE`; no names or mobile numbers), `village`, `pack`, `grade`, `qty_qtl`, `rate_per_qtl`, `gross_value_rs`, `commission_rs`, `commission_pct`, `hamali_rs`, `pay_date`, `is_own_sale`, `compare_with_agmarknet`, `market_raw`, `remarks`, `row_status`, `correction_note`, `source_file`.
2. **`fct_public_prices`** (One row per market and day from public source; backed by `public_prices_clean.parquet`)
   - `price_date`, `market_name`, `commodity`, `min_price_per_qtl`, `modal_price_per_qtl`, `max_price_per_qtl`, `price_unit` (`Rs./Quintal`), `arrival_qty`, `arrival_unit` (`Metric Tonnes`), `is_proxy` (`True` - every row labeled as **Sangli APMC proxy for Kolhapur, assumption not yet agreed**), `data_source` (`https://agmarknet.gov.in/daily-price-and-arrival-report`), `download_date` (`2026-12-28`). Missing dates are logged in `public_missing_days.csv`, never imputed.

### Supporting & Log Tables
1. **`dim_farmer`**: `farmer_code` (from client `PARTY_CODE` on `aavak` rows; no names or mobile numbers), `village`.
2. **`dim_trader`**: `trader_code` (from client `PARTY_CODE` on `vikri` rows: `T1`, `T2`, `L1`, `L2`, `E1`; no names or mobile numbers), `trader_type` (`Regular` or `Own Sale`).
3. **`dim_pack`**: `pack_id`, `raw_variety`, `clean_pack` (`Cube (1 kg)`, `Rawa (30 kg)`, `Powder`), `qtl_multiplier`.
4. **`dim_grade`**: `grade_id`, `raw_grade`, `clean_grade` (`No. 1`, `No. 2`, `No. 3`), `yard_price_benchmark` (`Max`, `Modal`, `Min`).
5. **`dim_calendar`**: `date_key`, `year`, `month`, `year_month`, `season` (`Harvest`, `Off-Season`, `Monsoon`).
6. **`dq_quarantine_log`** (`data/clean/quarantine.csv`): `source_file`, `source_row`, `txn_no`, `reason` (`Duplicate Row`, `Test Row (DEC-009)`, `Missing PARTY_CODE`, `Unknown VARIETY`, `Unknown GRADE`).

### Analytical Marts & Views
1. **`mart_patti_sale_match`**: Pairs farmer `aavak` rows to trader `vikri` rows using the confirmed two-tier rule (`DEC-004`): **Tier 1** matches exact same **date, pack, grade, and quantity**; **Tier 2** takes the **oldest unmatched arrival (FIFO)**. Any trader sale left unpaired is **not silently dropped**-it is written by name (`txn_no`, `source_file`, `party_code`, and reason) to a separate unpaired-sales list.
2. **`mart_auction_vs_agmarknet`**: Compares non-Powder, non-own-sale auctions (`compare_with_agmarknet = True`) against the daily public benchmark price (with the Sangli proxy label surfaced).
3. **`mart_powder_auctions` / `metric_powder_summary`**: Keeps `Powder` / `Pavdar` jaggery records completely separate from Agmarknet and Cube/Rawa comparisons (`DEC-005`).

---

## 3. Measures & Calculations
All measures are defined in one single SQL/Python calculation layer so the dashboard and report always display identical numbers:
- **Standard Rate per Quintal:** If `rate < 200`, multiply by `100`; otherwise keep as-is.
- **Auction vs. Yard Price Difference (`R12` / `metric_r12_price_fairness`):** `auction_rate_per_qtl - yard_benchmark_rate` (Grade 1 vs. Yard Max, Grade 2 vs. Yard Modal, Grade 3 vs. Yard Min on the same date). Excludes own-sales and `Powder` (`DEC-005`).
- **Commission Earned (`R13` / `metric_r13_commission_hamali`):** Actual recorded commission, or **3%** of auction value when blank (`DEC-003`), grouped by pack, grade, month, and own-sale flag.
- **Hamali Earned (`R13`):** Loading charges per box or quintal (`DEC-006`, blank treated as `0`), grouped by pack, grade, and month.
- **Arrivals by Village & Month (`R15` / `metric_r15_arrivals`):** Total `aavak` quantity (in quintals) grouped by village and `year_month`.
- **Payment Delay in Days (`R14`/`R16`):** `trader_paid_date - farmer_paid_date` using actual `PAY_DATE` where populated (with month-end fallback clearly flagged when blank).
- **Trader Outstanding Dues (`R16` / `metric_r14_r16_r17_trader_dues` & `metric_r16_trader_ledger`):** Reported in two views:
  1. **Matched Farmer-to-Trader Dues** (from `mart_patti_sale_match`, using the confirmed `DEC-004` matching rule).
  2. **Direct Trader Ledger** (built strictly from `vikri` rows using real `PARTY_CODE` values `T1`, `T2`, `L1`, `L2`, `E1`). **Farmer codes (`aavak` rows) are kept completely out of trader payables.**
- **Early Payout Interest Cost (`R17`):** **11%** annual interest calculated on the amount paid early to farmers until the trader pays (shown as an **estimate**, pending bank-verified settlement records).

---

## 4. Data Quality, Reconciliation & Validation Checks

### Automated Validation Gates
Before analytical tables are built, automated validation checks every file and stops on failure:
1. **Row Count Reconciliation:** `Raw Rows = Loaded + Loaded with Correction + Quarantined` for every monthly file and across all 12 files (**4,254 total**).
2. **Duplicates, Test Rows & Blank `PARTY_CODE`:** Duplicate records (51), test entries (9), and blank `PARTY_CODE` rows (185) are isolated into `dq_quarantine_log` with explicit reasons.
3. **Date & Weight Standardization:** All dates valid `YYYY-MM-DD` (day-first); all quantities converted accurately to quintals (`1 box/rawa = 30 kg`).
4. **Price Sanity Checks:** Quantities and rates strictly `> 0`; public prices follow `min_price <= modal_price <= max_price`.
5. **Privacy Check (No PII):** Automated check confirming zero personal names (`PARTY_NAME`) or mobile numbers (`MOBILE`) appear in any clean table, log, or dashboard view.
6. **Missing Market Days:** Holidays or missing dates in public market data are listed transparently in `public_missing_days.csv` and the Data Quality Note rather than guessed or imputed.
7. **Powder Separation Check:** Automated check confirming zero `Powder` rows appear in Agmarknet comparison tables (`DEC-005`).

### Current Per-File Reconciliation (4,254 Raw = 4,009 Clean + 245 Quarantined)
Verified against `logs\run_20261228_160406.log` (all **11/11 pytest acceptance & unit tests passed** in 1.80s):

| Source File | Raw Rows | Clean (Corrected) | Quarantined | Reconciled |
| :--- | ---: | ---: | ---: | :--- |
| `PGA_gul_2025_12.csv` | 580 | 539 | 41 | `True` |
| `PGA_gul_2026_01.csv` | 594 | 560 | 34 | `True` |
| `PGA_gul_2026_02.csv` | 604 | 577 | 27 | `True` |
| `PGA_gul_2026_03.csv` | 442 | 416 | 26 | `True` |
| `PGA_gul_2026_04.csv` | 327 | 302 | 25 | `True` |
| `PGA_gul_2026_05.csv` | 249 | 233 | 16 | `True` |
| `PGA_gul_2026_06.csv` | 126 | 120 | 6 | `True` |
| `PGA_gul_2026_07.csv` | 116 | 103 | 13 | `True` |
| `PGA_gul_2026_08.csv` | 128 | 121 | 7 | `True` |
| `PGA_gul_2026_09.csv` | 241 | 227 | 14 | `True` |
| `PGA_gul_2026_10.csv` | 323 | 305 | 18 | `True` |
| `PGA_gul_2026_11.csv` | 524 | 506 | 18 | `True` |
| **Total** | **4,254** | **4,009** | **245** | **`True`** |

- **Quarantine Breakdown (245 rows):** 185 `Missing PARTY_CODE` (held in quarantine per `DEC-012`), 51 `Duplicate Row`, and 9 `Test Row (DEC-009)`.
- **Public Market Data Verification:** `223` raw rows | `0` duplicate dates | `22` outside window | **`201` clean rows saved** | `164` missing calendar dates logged in `data/clean/public_missing_days.csv`.
- **Built Metric Tables & Exports (`harvestiq.duckdb`):**
  - `metric_r12_price_fairness`: **143 rows**
  - `metric_r13_commission_hamali`: **209 rows**
  - `metric_r14_r16_r17_trader_dues`: **12 rows**
  - `metric_r16_trader_ledger` (`vikri` rows only): **60 rows**
  - `metric_r15_arrivals`: **120 rows**
  - `metric_powder_summary` (isolated per `DEC-005`): **36 rows**
  - `unpaired_vikri_sales` (`data/clean/unpaired_sales.csv`): **799 rows**
- **Automated Test Suite:** `11 passed in 1.80s` (`test_acceptance.py` + `test_transforms.py`).

---

## 5. Build Principles & Client Approval Gate
- **Reproducible Single-Command Run:** One command (`python pipeline/run_with_log.py`) rebuilds all clean tables, metrics, and checks from scratch without modifying any raw client file.
- **Dashboard Usability:** Streamlit dashboard designed to load quickly (`< 5 seconds`) and remain readable on both desktop and mobile screens.
- **Confirmed Business Rules (Client Reply):**
  1. Blank commission defaults to **3%** (`DEC-003`).
  2. Farmer-to-trader matching uses same date, pack, grade, and quantity, taking the oldest unmatched row on ties (`DEC-004`). Any unpaired sale is listed by name in a separate list, not silently dropped.
  3. Powder is excluded from Agmarknet comparisons and shown separately (`DEC-005`).
  4. Blank hamali is treated as `0` (`DEC-006`).
  5. Dates follow day-first order (`DD/MM/YYYY`, `DEC-008`).
  6. Local variety/grade synonyms are limited to the confirmed list (`Pivla`, `Kala`, `Ghan`, `Bucket`, `Pavdar`).
  7. Direct Trader Ledger uses only `vikri` rows (`T1`, `T2`, `L1`, `L2`, `E1`); farmer codes are kept out of trader payables.
  8. The **185 blank-`PARTY_CODE` rows stay in quarantine** until the client decides (`DEC-012`); do not assign them to `UNKNOWN`.
- **Assumptions Logged in `docs/decision_log.md`:**
  1. Unit interpretation for bare-number `HAMALI` values (`DEC-006`).
  2. Keyword markers used to flag own-sales (`DEC-007`).
  3. Markers used to isolate test rows into quarantine (`DEC-009`).
  4. **Sangli APMC as proxy for Kolhapur APMC (`DEC-011`)** - assumption, not yet agreed; every public price row carries this label.
- **Approval Gate:** **Do not build past the first slice until the client approves it in writing.** Written sign-off is still required on `DEC-011` (Sangli proxy & R12 Grade 1/2/3 benchmark mapping), the 185 blank-`PARTY_CODE` rows (`DEC-012`), and the unmapped BRD synonym variants (`Ravva`, `Granule`, `Best`, `Medium`, `Dark`).
