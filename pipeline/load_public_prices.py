"""
Load and clean Sangli APMC Gur (Jaggery) public market benchmark prices & arrivals.
Source URL: https://agmarknet.gov.in/daily-price-and-arrival-report
Download Date: 2026-12-28
Proxy rationale: Kolhapur APMC has no Agmarknet Gur records after 2014;
Sangli APMC (~50 km away) is used as a proxy assumption (DEC-011, not yet agreed).
"""

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_FILE = ROOT / "data" / "clean" / "public_prices_clean.parquet"
MISSING_FILE = ROOT / "data" / "clean" / "public_missing_days.csv"

WINDOW_START = pd.Timestamp("2025-12-01").date()
WINDOW_END = pd.Timestamp("2026-11-30").date()

DATA_SOURCE_URL = "https://agmarknet.gov.in/daily-price-and-arrival-report"
DOWNLOAD_DATE = "2026-12-28"
PROXY_NOTE = "Sangli APMC proxy for Kolhapur APMC (assumption, not yet agreed - DEC-011)"


def find_public_price_file() -> Path:
    candidates = sorted(
        p for p in RAW_DIR.glob("*.csv")
        if not p.name.startswith("PGA_gul_")
    )
    if not candidates:
        raise FileNotFoundError(
            f"No public market CSV found in {RAW_DIR}. "
            "Place the Agmarknet Sangli CSV there."
        )
    # Prefer the combined Daily Price Arrival Report if multiple CSVs exist
    for p in candidates:
        if "daily price arrival report" in p.name.lower():
            return p
    return candidates[0]


def _read_agmarknet_csv(raw_file: Path) -> pd.DataFrame:
    """Handle optional title banner row in Agmarknet Daily Price Arrival exports."""
    with open(raw_file, "r", encoding="utf-8", errors="replace") as f:
        first_line = f.readline()
    skip = 1 if "daily price arrival report" in first_line.lower() else 0
    return pd.read_csv(raw_file, skiprows=skip)


def main() -> None:
    raw_file = find_public_price_file()
    print(f"Reading public prices from: {raw_file.name}")

    df = _read_agmarknet_csv(raw_file)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    rename_map = {
        "arrival_date": "price_date",
        "reported_date": "price_date",
        "date": "price_date",
        "min_price": "min_price_qtl",
        "max_price": "max_price_qtl",
        "modal_price": "modal_price_qtl",
        "arrival_quantity": "arrival_qty",
        "market": "market_raw",
        "market_name": "market_raw",
        "district": "district",
        "state": "state",
        "state/ut": "state",
        "commodity": "commodity",
        "commodity_code": "commodity_code",
        "variety": "variety",
        "grade": "grade",
        "price_unit": "price_unit",
        "arrival_unit": "arrival_unit",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    # Parse day-first dates (supports both DD/MM/YYYY and DD-MM-YYYY)
    df["price_date"] = pd.to_datetime(
        df["price_date"], dayfirst=True, errors="coerce"
    ).dt.date

    # Normalize market name spelling ('APMC Sangli ' -> 'Sangli APMC')
    df["market_raw"] = df["market_raw"].astype(str).str.strip()
    df["market_name"] = "Sangli APMC"
    df["is_proxy"] = True
    df["proxy_note"] = PROXY_NOTE
    df["data_source"] = DATA_SOURCE_URL
    df["download_date"] = DOWNLOAD_DATE

    if "price_unit" not in df.columns:
        df["price_unit"] = "Rs./Quintal"
    if "arrival_qty" not in df.columns:
        df["arrival_qty"] = None
    if "arrival_unit" not in df.columns:
        df["arrival_unit"] = None

    # Strip thousands commas before numeric conversion (e.g. "5,300.00")
    for col in ["min_price_qtl", "max_price_qtl", "modal_price_qtl", "arrival_qty"]:
        df[col] = pd.to_numeric(
            df[col].astype(str).str.replace(",", "", regex=False).str.strip(),
            errors="coerce",
        )

    raw_count = len(df)
    df = df.dropna(subset=["price_date", "min_price_qtl", "max_price_qtl", "modal_price_qtl"])

    # Deduplicate identical dates caused by 'APMC Sangli ' vs 'Sangli APMC'
    dedup_df = df.drop_duplicates(subset=["price_date"], keep="first").copy()
    dups_removed = raw_count - len(dedup_df)

    # Filter to BRD project window (2025-12-01 to 2026-11-30)
    in_window = dedup_df[
        (dedup_df["price_date"] >= WINDOW_START) & (dedup_df["price_date"] <= WINDOW_END)
    ].copy()
    out_of_window = len(dedup_df) - len(in_window)

    out_cols = [
        "price_date",
        "market_name",
        "commodity",
        "variety",
        "grade",
        "min_price_qtl",
        "max_price_qtl",
        "modal_price_qtl",
        "price_unit",
        "arrival_qty",
        "arrival_unit",
        "is_proxy",
        "proxy_note",
        "data_source",
        "download_date",
    ]
    out = in_window[out_cols].sort_values("price_date").reset_index(drop=True)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_FILE, index=False)

    # Record missing calendar dates for R7 transparency
    full_range = pd.date_range(WINDOW_START, WINDOW_END, freq="D").date
    missing = sorted(set(full_range) - set(out["price_date"]))
    pd.DataFrame({"missing_date": missing, "market_name": "Sangli APMC"}).to_csv(
        MISSING_FILE, index=False
    )

    print(
        f"Public prices loaded: raw={raw_count}, dup_dates_removed={dups_removed}, "
        f"outside_window={out_of_window}, clean_saved={len(out)} -> {OUT_FILE}"
    )
    print(f"Missing calendar dates logged: {len(missing)} -> {MISSING_FILE}")


if __name__ == "__main__":
    main()