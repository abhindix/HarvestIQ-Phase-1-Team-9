# Design Document - Jaggery Auction Analytics

**Prepared by:** Suraj Kumar  
**Date:** 26 December 2026  

---

## 1. Data Flow & Build Process
- **Inputs:** Twelve monthly CSV files (Dec 2025 to Nov 2026, 4,254 total rows) kept locally outside Git, plus daily Kolhapur and Sangli APMC jaggery prices from Agmarknet / CEDA.
- **Cleaning & Build:** A single Python 3.11 script (`python src/run_pipeline.py`) parses dates, converts weights to quintals (1 box/rawa = 0.30 qtl), normalizes rates (< 200 multiplied by 100), hashes farmer names/phones into anonymous IDs, and separates bad rows.
- **Outputs:** Clean Parquet files and DuckDB tables feeding the Streamlit dashboard and final report.

---

## 2. Target Tables
- **`fact_auctions`:** Clean auction rows (`txn_no`, `txn_date`, `txn_type`, `farmer_code`, `trader_code`, `pack`, `grade`, `qty_qtl`, `rate_qtl`, `gross_amt`, `commission_amt`, `hamali_amt`, `is_own_sale`, `farmer_paid_date`, `trader_paid_date`).
- **`fact_public_prices`:** Daily APMC market prices (`price_date`, `market_name`, `grade`, `min_price`, `modal_price`, `max_price`, `arrivals_qtl`, `source`, `is_missing_day`).
- **Dimensions:** `dim_farmers` (masked codes only), `dim_traders`, `dim_packs` (1 kg Cube, 30 kg Rawa, Powder), `dim_grades` (No. 1, No. 2, No. 3), and `dim_calendar`.
- **`dq_quarantine_log`:** Tracks every removed row with its `txn_no`, source file, and quarantine reason.

---

## 3. Row Accounting & Validation Checks
- **100% Row Accounting:** `Loaded Clean Rows + Quarantined Rows = 4,254` raw rows across all 12 files.
- **Duplicate & Test Filter:** Exact duplicates and test entries move to `dq_quarantine_log` with documented counts.
- **Sanity & Privacy Checks:** Ensures `qty > 0`, `rate > 0`, `min <= modal <= max`, and zero farmer names or phone numbers appear anywhere in outputs.

---

## 4. Business Measures
- **Normalized Rate:** Rates under 200 treated as per-kg (`rate * 100`); others as per-quintal.
- **Yard Price Gap:** Auction rate minus APMC benchmark (Grade 1 vs. Max, Grade 2 vs. Modal, Grade 3 vs. Min).
- **Commission & Hamali:** 3% default commission (own sales separated) and standardized hamali charges by pack, grade, and month.
- **Working Capital & Interest:** Days between farmer payout and trader receipt, month-end FIFO dues, and 11% annual early-payout interest.

---

## 5. Public Market Data Source
- Daily jaggery prices and arrivals come from **Agmarknet / CEDA** for **Kolhapur APMC**.
- Where 2025–2026 Kolhapur records are unavailable on Agmarknet/CEDA, **Sangli APMC** (same sugarcane belt) is used as a proxy pending client confirmation, with holidays flagged rather than imputed.

---

## 6. Key Risks & Mitigations
- **Missing Kolhapur Data:** Using Sangli APMC proxy and noting gaps clearly in the report.
- **Unmatched Patti-to-Sale Links:** Using date, grade, and pack matching rules where direct lot IDs are missing.
- **Missing Payment Dates:** Documenting assumptions for working capital float if payout timestamps are absent in raw exports.
- **Approval Gate:** Build work beyond the first slice stays paused until Snehal approves this design.
