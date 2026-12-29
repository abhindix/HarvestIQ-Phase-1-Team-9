"""
HarvestIQ Phase 1 — Validation Gate
- Validates data/clean/auctions_clean.parquet against the Pandera schema.
- Strictly forbids PII columns (PARTY_NAME, MOBILE, name, phone, etc.) (DEC-001).
- Verifies reconciliation.csv row accounting and Powder exclusion (DEC-005).
"""

from pathlib import Path
import sys

import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data" / "clean"
CLEAN_PARQUET = CLEAN_DIR / "auctions_clean.parquet"
RECON_CSV = CLEAN_DIR / "reconciliation.csv"

FORBIDDEN_PII_COLUMNS = {
    "party_name",
    "farmer_name",
    "trader_name",
    "name",
    "mobile",
    "phone",
    "phone_no",
    "contact",
    "address",
}

SCHEMA = DataFrameSchema(
    {
        "txn_no": Column(str, nullable=False),
        "txn_date": Column(str, nullable=False),
        "year_month": Column(str, Check.str_matches(r"^\d{4}-\d{2}$"), nullable=False),
        "txn_type": Column(str, Check.isin(["aavak", "vikri"]), nullable=False),
        # DEC-001 updated: retains client's own PARTY_CODE (e.g., F1315, T1, L1, E1)
        "party_code": Column(str, Check.str_matches(r"^[A-Z0-9_-]+$"), nullable=False),
        "village": Column(str, nullable=False),
        "market_raw": Column(str, nullable=False),
        "pack": Column(str, Check.isin(["Cube (1 kg)", "Rawa (30 kg)", "Powder"]), nullable=False),
        "grade": Column(str, Check.isin(["No. 1", "No. 2", "No. 3"]), nullable=False),
        "raw_unit": Column(str, nullable=False),
        "qty_qtl": Column(float, Check.greater_than(0), nullable=False),
        "rate_per_qtl": Column(float, Check.greater_than(0), nullable=False),
        "gross_value_rs": Column(float, Check.greater_than(0), nullable=False),
        "commission_pct": Column(float, Check.greater_than_or_equal_to(0), nullable=False),
        "commission_rs": Column(float, Check.greater_than_or_equal_to(0), nullable=False),
        "hamali_rs": Column(float, Check.greater_than_or_equal_to(0), nullable=False),
        "pay_date": Column(str, nullable=True),
        "is_own_sale": Column(bool, nullable=False),
        "compare_with_agmarknet": Column(bool, nullable=False),
        "row_status": Column(str, Check.isin(["loaded", "loaded_with_correction"]), nullable=False),
        "source_file": Column(str, nullable=False),
    },
    strict=False,
)


def main() -> None:
    if not CLEAN_PARQUET.exists():
        print(f"VALIDATION FAILED: missing {CLEAN_PARQUET}")
        sys.exit(1)

    df = pd.read_parquet(CLEAN_PARQUET)

    # 1. Forbidden PII column check (DEC-001)
    bad_pii = [c for c in df.columns if c.lower().strip() in FORBIDDEN_PII_COLUMNS]
    if bad_pii:
        print(f"VALIDATION FAILED: forbidden PII columns found: {bad_pii}")
        sys.exit(1)

    # 2. Powder exclusion check (DEC-005)
    bad_powder = df[(df["pack"] == "Powder") & (df["compare_with_agmarknet"])]
    if len(bad_powder) > 0:
        print(f"VALIDATION FAILED: {len(bad_powder)} Powder rows flagged for Agmarknet comparison.")
        sys.exit(1)

    # 3. Reconciliation check
    if not RECON_CSV.exists():
        print(f"VALIDATION FAILED: missing {RECON_CSV}")
        sys.exit(1)
    recon = pd.read_csv(RECON_CSV)
    if not recon["check_reconciled"].all():
        print("VALIDATION FAILED: one or more files failed row reconciliation.")
        sys.exit(1)

    # 4. Pandera schema check
    try:
        SCHEMA.validate(df, lazy=True)
    except pa.errors.SchemaErrors as exc:
        print("VALIDATION FAILED:")
        print(exc.failure_cases.to_string(index=False))
        sys.exit(1)

    print(f"VALIDATION PASSED: {len(df)} clean rows verified across {len(recon)} files.")


if __name__ == "__main__":
    main()