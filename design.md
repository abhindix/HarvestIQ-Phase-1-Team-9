# Design Document - HarvestIQ Phase 1 (Panchganga Gul Adat)

**Prepared by:** Suraj Kumar (Logic-Veda Team 9)  
**Additional Design Details by:** Abhinav Dixit (Logic-Veda Team 9)    
**Date:** 26 December 2026  
**Project:** Jaggery Auction & Commission Analytics (Release 1.0)  
**Market:** Shahu Market Yard, Kolhapur (Dec 2025 - Nov 2026)  
**Status:** Proposed Design - **Awaiting Client Approval** (No production build or final reporting will be treated as accepted until approved in writing by the client.)

---

## 1. Data Flow

* **Client Input Files:** Twelve monthly auction files (`PGA_gul_2025_12.csv` through `PGA_gul_2026_11.csv`, 4,254 raw rows total) stored locally outside Git. Raw columns include: `TXN_NO`, `TXN_DATE`, `TYPE`, `PARTY_CODE`, `PARTY_NAME`, `MOBILE`, `VILLAGE`, `VARIETY`, `GRADE`, `QTY`, `UNIT`, `RATE`, `AMOUNT`, `MARKET`, `PAY_DATE`, `REMARKS`, `COMMISSION`, and `HAMALI`.
* **Public Market Data:** Daily Gur/Jaggery market prices downloaded from **CEDA Agmarknet** (`agmarknet.ceda.ashoka.edu.in`) and/or **Agmarknet** (`agmarknet.gov.in`). Because Kolhapur APMC Gur records are unavailable for Dec 2025 - Nov 2026, **Sangli APMC** is proposed as the regional benchmark proxy (`DEC-011`) pending client approval.
* **Planned Cleaning & Standardization Steps:**
  * Parse mixed **day-first** date formats (`DD/MM/YYYY`, `DD-MM-YY`, etc.) to `YYYY-MM-DD`, so `04/05/2026` is treated as `4 May 2026` (`DEC-008`).
  * Convert all weights to quintals (`1 box` or `1 rawa` = `30 kg` = `0.30 qtl`; `1 kg` = `0.01 qtl`).
  * Standardize rates to per-quintal (rates below `200` treated as per-kg and multiplied by `100`).
  * Default blank `COMMISSION` to **3%** (`DEC-003`).
  * Treat blank `HAMALI` as **0**, and record the unit assumption for bare-number `HAMALI` values in `docs/decision_log.md` (`DEC-006`).
  * Map local variety/grade synonyms using only the confirmed list: `Pivla = No. 1`, `Kala = No. 3`, `Ghan = Cube`, `Bucket = Rawa`, `Pavdar = Powder`.
  * Flag own-sales using configured keyword markers recorded in `docs/decision_log.md` (`DEC-007`).
  * **Privacy (`DEC-001`):** Drop all personal contact fields (`PARTY_NAME`, `MOBILE`) during ingestion so zero personal names or phone numbers appear in clean tables, logs, Git, Docker, or dashboards. Retain the client's existing **`PARTY_CODE`** directly so the client can identify farmers and traders in their own ledger without needing a separate lookup file.
  * Separate duplicate rows, test entries (using markers logged in `DEC-009`), and invalid records into a quarantine log with explicit reasons.
* **Target Outputs:** Clean Parquet files, a DuckDB analytical warehouse, a partner-facing Streamlit dashboard, a Data Quality Note, and a Findings Report.

---

## 2. Planned Tables Structure (DuckDB & Parquet)

### Main Fact Tables

1. **`fct_auctions`** *(One row per clean auction entry)*
   * `txn_no`, `txn_date`, `year_month`, `txn_type` (`aavak` / `vikri`), `party_code` (client's existing `PARTY_CODE`; no names or mobile numbers), `village`, `pack`, `grade`, `qty_qtl`, `rate_per_qtl`, `gross_value_rs`, `commission_rs`, `hamali_rs`, `pay_date`, `is_own_sale`, `row_status`, `correction_note`, `source_file`.
2. **`fct_public_prices`** *(One row per market and day from public source)*
   * `price_date`, `market_name`, `commodity`, `min_price_per_qtl`, `modal_price_per_qtl`, `max_price_per_qtl`, `is_proxy`, `data_source`, `download_date`. *(Note: Public arrivals column will be included if available in the source export; missing dates will be logged, never imputed.)*

### Supporting & Log Tables

3. **`dim_farmer`**: `farmer_code` (from client `PARTY_CODE`; no names or mobile numbers), `village`.
4. **`dim_trader`**: `trader_code` (from client `PARTY_CODE`; no names or mobile numbers), `trader_type` (Regular or Own Sale).
5. **`dim_pack`**: `pack_id`, `raw_variety`, `clean_pack` (`Cube (1 kg)`, `Rawa (30 kg)`, `Powder`), `qtl_multiplier`.
6. **`dim_grade`**: `grade_id`, `raw_grade`, `clean_grade` (`No. 1`, `No. 2`, `No. 3`), `yard_price_benchmark` (`Max`, `Modal`, `Min`).
7. **`dim_calendar`**: `date_key`, `year`, `month`, `year_month`, `season` (Harvest, Off-Season, Monsoon).
8. **`dq_quarantine_log`** *(CSV / audit table)*: `source_file`, `source_row`, `txn_no`, `reason` (Duplicate, Test Row, Invalid Value).

### Analytical Marts (Planned Views)

9. **`mart_patti_sale_match`**: Pairs farmer `aavak` rows to trader `vikri` rows on **same date, pack, grade, and quantity**, taking the **oldest unmatched row** on ties (`DEC-004`).
10. **`mart_auction_vs_agmarknet`**: Compares non-Powder, non-own-sale auctions against the daily public benchmark price.
11. **`mart_powder_auctions`**: Keeps **Powder / Pavdar** jaggery records completely separate from Agmarknet comparisons (`DEC-005`).

---

## 3. Measures & Calculations

All measures will be defined in **one single SQL/Python calculation layer** so the dashboard and report always display identical numbers:

* **Standard Rate per Quintal:** If `rate < 200`, multiply by `100`; otherwise keep as-is.
* **Auction vs. Yard Price Difference (R12):** `auction_rate_per_qtl - yard_benchmark_rate` (Grade 1 vs. Yard Max, Grade 2 vs. Yard Modal, Grade 3 vs. Yard Min on the same date). Excludes own-sales and **Powder** (`DEC-005`).
* **Commission Earned (R13):** Actual recorded commission, or **3%** of auction value when blank (`DEC-003`), grouped by pack, grade, month, and own-sale flag.
* **Hamali Earned (R13):** Loading charges per box or quintal (`DEC-006`, blank treated as `0`), grouped by pack, grade, and month.
* **Arrivals by Village & Month (R15):** Total `aavak` quantity (in quintals) grouped by `village` and `year_month`.
* **Payment Delay in Days (R14/R16):** `trader_paid_date - farmer_paid_date` using actual `PAY_DATE` where populated (with month-end fallback clearly flagged when blank).
* **Trader Outstanding Dues (R16):** Reported in two views:
  1. *Matched Farmer-to-Trader Dues* (from `mart_patti_sale_match`, using the confirmed `DEC-004` matching rule), and
  2. *Direct Trader Ledger* (supplemental view from `vikri` rows directly, where every row carries the trader's real `PARTY_CODE`—zero `UNMATCHED` rows).
* **Early Payout Interest Cost (R17):** `11%` annual interest calculated on the amount paid early to farmers until the trader pays.

---

## 4. Planned Data Quality & Validation Checks

Before any analytical table is built, automated validation will check every file and stop on failure:

1. **Row Count Reconciliation:** `Raw Rows = Loaded + Loaded with Correction + Quarantined` for every monthly file and across all 12 files (`4,254` total).
2. **Duplicates & Test Rows:** Duplicate records and test entries isolated into `dq_quarantine_log` with a clear reason.
3. **Date & Weight Standardization:** All dates valid `YYYY-MM-DD` (day-first); all quantities converted accurately to quintals (`1 box/rawa = 30 kg`).
4. **Price Sanity Checks:** Quantities and rates strictly `> 0`; public prices follow `min_price <= modal_price <= max_price`.
5. **Privacy Check (No PII):** Automated check confirming zero personal names (`PARTY_NAME`) or mobile numbers (`MOBILE`) appear in any clean table, log, or dashboard view.
6. **Missing Market Days:** Holidays or missing dates in public market data listed transparently in the Data Quality Note rather than guessed or imputed.
7. **Powder Separation Check:** Automated check confirming zero Powder rows appear in Agmarknet comparison tables (`DEC-005`).

---

## 5. Build Principles & Client Approval Gate

* **Reproducible Single-Command Run:** One command will rebuild all clean tables, metrics, and checks from scratch without modifying any raw client file.
* **Dashboard Usability:** Streamlit dashboard designed to load quickly (< 5 seconds) and remain readable on both desktop and mobile screens.
* **Confirmed Business Rules (Client Reply):**
  1. Blank commission defaults to **3%** (`DEC-003`).
  2. Farmer-to-trader matching uses **same date, pack, grade, and quantity**, taking the **oldest unmatched row** on ties (`DEC-004`).
  3. **Powder** is excluded from Agmarknet comparisons and shown separately (`DEC-005`).
  4. Blank hamali is treated as **0** (`DEC-006`).
  5. Dates follow **day-first** order (`DD/MM/YYYY`, `DEC-008`).
  6. Local variety/grade synonyms are limited to the confirmed list (`Pivla`, `Kala`, `Ghan`, `Bucket`, `Pavdar`).
* **Assumptions Logged in `decision_log.md` (Delegated by Client):**
  1. Unit interpretation for bare-number `HAMALI` values (`DEC-006`).
  2. Keyword markers used to flag own-sales (`DEC-007`).
  3. Markers used to isolate test rows into quarantine (`DEC-009`).
* **Remaining Item Requiring Client Sign-Off:**
  1. Written approval of **Sangli APMC as proxy** for Kolhapur APMC (`DEC-011`) and the **R12 benchmark mapping** (Grade 1:Max, Grade 2:Modal, Grade 3:Min).
* **Approval Gate:** Implementation, final dashboard sign-off, and client-facing findings report will be finalized only after **the client** gives written approval on this design document.
