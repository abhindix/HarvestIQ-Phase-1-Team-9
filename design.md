Design Document - HarvestIQ Phase 1 (Panchganga Gul Adat)

Prepared by: Suraj Kumar
Date: 25 December 2026
Project: Jaggery Auction & Commission Analytics (Release 1.0)

1. Data Flow

• Input files: Twelve monthly client CSV files (PGA_gul_2025_12.csv to PGA_gul_2026_11.csv, 4,254 rows total) kept locally outside Git, along with daily Kolhapur APMC jaggery prices and arrivals downloaded from Agmarknet / CEDA.
• Cleaning steps: A Python 3.11+ script (using pandas and pandera) that fixes mixed date formats, converts all weights to quintals (1 box or rawa = 30 kg), standardizes rates (rates below 200 treated as per kg and multiplied by 100), replaces farmer names and phone numbers with anonymous codes, and moves duplicate or test rows into a separate log file.
• Output tables: Clean Parquet files and DuckDB tables (fact_auctions, fact_public_prices, dim_farmers, dim_traders, dim_packs, dim_grades, dim_calendar, and dq_quarantine_log) that feed the Streamlit dashboard and final report.

2. Tables Structure (DuckDB & Parquet)


Main Fact Tables

1. fact_auctions (One row per clean auction entry)
	• txn_no (Primary Key), txn_date (YYYY-MM-DD), txn_type (Aavak / Vikri), farmer_code, trader_code, pack_id, grade_id, qty_qtl, rate_per_qtl, total_amount, commission_pct, commission_amt, hamali_amt, is_own_sale, farmer_paid_date, trader_paid_date.
2. fact_public_prices (One row per market, grade, and day from Agmarknet)
	• price_date, market_name (Kolhapur), commodity (Jaggery), grade, min_price, modal_price, max_price, arrivals_qtl, data_source, download_date, is_missing_day.

Supporting & Log Tables

3. dim_farmers: farmer_code (masked code only; no names or mobile numbers), village (if provided).
4. dim_traders: trader_code, trader_type (Regular or Own Sale).
5. dim_packs: pack_id, raw_variety, clean_pack (1 kg Cube, 30 kg Rawa, Powder), qtl_multiplier.
6. dim_grades: grade_id, raw_grade, clean_grade (No. 1, No. 2, No. 3), yard_price_benchmark (Max, Modal, Min).
7. dim_calendar: date_key, year, month, season (Harvest, Off-Season, Monsoon).
8. dq_quarantine_log: txn_no, file_name, reason (Duplicate, Test Row, Invalid Value), rows_affected.

3. Measures & Calculations

All calculations will be written once in SQL/Python so the dashboard and report show exact matching numbers:
• Standard Rate per Quintal: If rate < 200, multiply by 100; otherwise keep as is.
• Auction vs. Yard Price Difference: auction_rate_per_qtl - kolhapur_yard_rate (Grade 1 compared to Yard Max, Grade 2 to Yard Modal, Grade 3 to Yard Min on the same date).
• Commission Earned: 3% of auction value (unless a different rate is written), grouped by pack, grade, and month. Own sales are separated.
• Hamali Earned: Loading charges per box or per quintal, grouped by pack, grade, and month.
• Payment Delay (Days): trader_paid_date - farmer_paid_date per trader.
• Trader Outstanding Dues: Unpaid amount per trader at the end of each month (clearing oldest dues first).
• Early Payout Interest Cost: 11% annual interest calculated on the amount paid early to farmers until the trader pays.

4. Data Quality & Validation Checks

The script will check every file before loading and stop with a clear message if something breaks:
1. Row Count Check: Clean Rows + Quarantined Rows = 4,254 (exact match with raw files).
2. Duplicates & Test Rows: Any duplicate rows or test entries will be separated into dq_quarantine_log with a clear reason.
3. Date & Weight Check: All dates converted to YYYY-MM-DD, and all quantities converted properly to quintals (1 box/rawa = 30 kg).
4. Price Sanity Check: Quantity and rates must be greater than 0, and public prices must follow min_price <= modal_price <= max_price.
5. Privacy Check (No Personal Data): Automated check to verify that zero farmer names or phone numbers appear in any table, log, or dashboard screen.
6. Missing Market Days: Holidays or missing dates in Agmarknet data will be listed clearly in the data quality note instead of guessing prices.

5. Build & Approval Rules

• Reproducible Run: One command (python src/run_pipeline.py) will rebuild all tables from scratch without touching raw files.
• Dashboard Speed: Streamlit dashboard will load in under 5 seconds and work smoothly on mobile screens.
• Client Approval Gate: No build work beyond the first data slice will be done until Snehal Kulkarni gives written approval on this document.
