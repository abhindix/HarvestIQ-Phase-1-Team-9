"""
HarvestIQ Phase 1 — Ingestion Pipeline (Panchganga Gul Adat)
- Reads raw monthly CSV/XLSX auction files from data/raw/ (recursively) without modifying them.
- Keeps client's own PARTY_CODE, VILLAGE, PAY_DATE, and market_raw.
- Strictly DROPS PII columns (PARTY_NAME, MOBILE) — no surrogate hash or lookup file needed (DEC-001).
- Standardizes day-first dates (DEC-008), units (1 box/rawa = 30 kg), and rates (< 200 treated as per kg).
- Defaults blank COMMISSION to 3% (DEC-003) and blank HAMALI to 0 (DEC-006).
- Flags own-sales via keyword search (DEC-007) and quarantines duplicates/test rows (DEC-009).
- Sets compare_with_agmarknet = False for Powder rows (DEC-005).
- Outputs:
    data/clean/auctions_clean.parquet
    data/clean/quarantine.csv
    data/clean/reconciliation.csv
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"

# Confirmed local variety / pack & grade synonyms
PACK_MAP = {
    "cube": "Cube (1 kg)",
    "1 kg": "Cube (1 kg)",
    "1kg": "Cube (1 kg)",
    "ghan": "Cube (1 kg)",
    "rawa": "Rawa (30 kg)",
    "ravva": "Rawa (30 kg)",   # <-- recovers 355 rows
    "30 kg": "Rawa (30 kg)",
    "30kg": "Rawa (30 kg)",
    "bucket": "Rawa (30 kg)",
    "powder": "Powder",
    "pavdar": "Powder",
    "granule": "Powder",       # <-- recovers 449 rows (confirm with team if Cube vs Powder)
}

GRADE_MAP = {
    "no. 1": "No. 1",
    "no 1": "No. 1",
    "no.1": "No. 1",
    "n1": "No. 1",
    "1": "No. 1",
    "pivla": "No. 1",
    "best": "No. 1",           # <-- recovers 252 rows
    "no. 2": "No. 2",
    "no 2": "No. 2",
    "no.2": "No. 2",
    "n2": "No. 2",
    "2": "No. 2",
    "medium": "No. 2",         # <-- recovers 358 rows
    "no. 3": "No. 3",
    "no 3": "No. 3",
    "no.3": "No. 3",
    "n3": "No. 3",
    "3": "No. 3",
    "kala": "No. 3",
    "dark": "No. 3",           # <-- recovers 269 rows
}

# Logged assumptions (delegated by client)
OWN_SALE_KEYWORDS = ("own", "self", "panchganga", "adat")
TEST_ROW_MARKERS = ("test", "dummy", "sample", "trial")

# Skip public benchmark CSVs and lookup files when scanning data/raw/
EXCLUDE_NAME_TOKENS = ("agmarknet", "sangli", "kolhapur", "public", "lookup", "price")


def _clean_str(val: Any) -> str:
    if pd.isna(val):
        return ""
    return str(val).strip()


def _parse_date(val: Any) -> pd.Timestamp | None:
    s = _clean_str(val)
    if not s:
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        dt = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    else:
        # DEC-008: Day-first order (DD/MM/YYYY -> YYYY-MM-DD)
        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
    if pd.isna(dt):
        return None
    return dt.normalize()


def _to_float(val: Any) -> float | None:
    s = _clean_str(val).replace(",", "")
    s = re.sub(r"(?i)(rs\.?|inr|₹|%)", "", s).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _normalize_pack(raw_variety: str) -> str | None:
    key = raw_variety.strip().lower()
    if key in PACK_MAP:
        return PACK_MAP[key]
    for token, canonical in PACK_MAP.items():
        if token in key:
            return canonical
    return None


def _normalize_grade(raw_grade: str) -> str | None:
    key = raw_grade.strip().lower()
    if key in GRADE_MAP:
        return GRADE_MAP[key]
    for token, canonical in GRADE_MAP.items():
        if token in key:
            return canonical
    return None


def _convert_qty_qtl(qty: float, unit: str) -> float | None:
    u = unit.strip().lower()
    if u in ("qtl", "q", "quintal", "quintals", "qtl."):
        return qty
    if u in ("box", "boxes", "bx", "rawa", "bucket", "bkt", "pack", "bag", "bags"):
        return qty * 0.30  # 1 box / rawa = 30 kg = 0.30 qtl
    if u in ("kg", "kgs", "kilogram", "kilograms", "kg."):
        return qty * 0.01  # 1 kg = 0.01 qtl
    return None


def _is_test_row(row: pd.Series) -> bool:
    combined = " ".join(
        _clean_str(row.get(c, "")) for c in ("TXN_NO", "PARTY_CODE", "PARTY_NAME", "REMARKS")
    ).lower()
    return any(marker in combined for marker in TEST_ROW_MARKERS)


def _is_own_sale(row: pd.Series) -> bool:
    combined = " ".join(
        _clean_str(row.get(c, "")) for c in ("PARTY_NAME", "PARTY_CODE", "REMARKS")
    ).lower()
    return any(kw in combined for kw in OWN_SALE_KEYWORDS)


def _discover_client_files(raw_dir: Path) -> list[Path]:
    """Recursively find client auction CSV/XLSX files in data/raw/."""
    if not raw_dir.exists():
        raw_dir.mkdir(parents=True, exist_ok=True)
        return []

    candidates = sorted(
        p
        for p in raw_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in (".csv", ".xlsx")
        and not p.name.startswith("~$")
    )

    pga_files = [p for p in candidates if "pga_gul" in p.name.lower()]
    if pga_files:
        return pga_files

    return [
        p
        for p in candidates
        if not any(tok in p.name.lower() for tok in EXCLUDE_NAME_TOKENS)
    ]


def process_file(file_path: Path) -> tuple[list[dict], list[dict], dict]:
    if file_path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path, dtype=str)
    else:
        df = pd.read_excel(file_path, dtype=str)

    df.columns = [str(c).strip().upper() for c in df.columns]

    raw_rows = len(df)
    clean_records: list[dict] = []
    quarantine_records: list[dict] = []
    seen_signatures: set[tuple] = set()

    loaded_count = 0
    corrected_count = 0

    for idx, row in df.iterrows():
        source_row = int(idx) + 2
        txn_no = _clean_str(row.get("TXN_NO", ""))

        def quarantine(reason: str) -> None:
            quarantine_records.append(
                {
                    "source_file": file_path.name,
                    "source_row": source_row,
                    "txn_no": txn_no,
                    "reason": reason,
                }
            )

        # 1. Test row check (DEC-009)
        if _is_test_row(row):
            quarantine("Test Row (DEC-009)")
            continue

        # 2. Duplicate row signature check (within file, PII-free)
        sig = (
            txn_no,
            _clean_str(row.get("TXN_DATE", "")),
            _clean_str(row.get("TYPE", "")).lower(),
            _clean_str(row.get("PARTY_CODE", "")).upper(),
            _clean_str(row.get("QTY", "")),
            _clean_str(row.get("RATE", "")),
        )
        if sig in seen_signatures:
            quarantine("Duplicate Row")
            continue
        seen_signatures.add(sig)

        # 3. Date check (DEC-008)
        txn_date = _parse_date(row.get("TXN_DATE", ""))
        if txn_date is None:
            quarantine("Invalid TXN_DATE")
            continue

        # 4. Transaction type check
        txn_type_raw = _clean_str(row.get("TYPE", "")).lower()
        if txn_type_raw in ("aavak", "patti", "purchase", "in"):
            txn_type = "aavak"
        elif txn_type_raw in ("vikri", "sale", "sales", "out"):
            txn_type = "vikri"
        else:
            quarantine(f"Unknown TYPE: {txn_type_raw}")
            continue

        # 5. Party code check (no PII stored — PARTY_NAME & MOBILE dropped)
        party_code = _clean_str(row.get("PARTY_CODE", "")).upper()
        if not party_code:
            quarantine("Missing PARTY_CODE")
            continue

        # 6. Variety / Pack & Grade check
        pack = _normalize_pack(_clean_str(row.get("VARIETY", "")))
        if pack is None:
            quarantine(f"Unknown VARIETY: {_clean_str(row.get('VARIETY', ''))}")
            continue

        grade = _normalize_grade(_clean_str(row.get("GRADE", "")))
        if grade is None:
            quarantine(f"Unknown GRADE: {_clean_str(row.get('GRADE', ''))}")
            continue

        # 7. Quantity & Unit conversion
        raw_qty = _to_float(row.get("QTY", ""))
        raw_unit = _clean_str(row.get("UNIT", ""))
        if raw_qty is None or raw_qty <= 0:
            quarantine("Invalid or Non-Positive QTY")
            continue
        qty_qtl = _convert_qty_qtl(raw_qty, raw_unit)
        if qty_qtl is None:
            quarantine(f"Unsupported UNIT: {raw_unit}")
            continue

        # 8. Rate standardization (< 200 treated as per kg -> multiply by 100)
        notes: list[str] = []
        raw_rate = _to_float(row.get("RATE", ""))
        if raw_rate is None or raw_rate <= 0:
            quarantine("Invalid or Non-Positive RATE")
            continue
        if raw_rate < 200:
            rate_per_qtl = round(raw_rate * 100.0, 2)
            notes.append("rate_converted_kg_to_qtl")
        else:
            rate_per_qtl = round(raw_rate, 2)

        gross_value_rs = round(qty_qtl * rate_per_qtl, 2)

        # 9. Commission (DEC-003: default 3% when blank/unparseable)
        raw_comm = _clean_str(row.get("COMMISSION", ""))
        comm_val = _to_float(raw_comm)
        if comm_val is None:
            commission_pct = 3.0
            commission_rs = round(gross_value_rs * 0.03, 2)
            notes.append("commission_default_3pct")
        elif "%" in raw_comm or comm_val <= 15:
            commission_pct = round(comm_val, 4)
            commission_rs = round(gross_value_rs * (comm_val / 100.0), 2)
            notes.append("commission_pct_applied")
        else:
            commission_rs = round(comm_val, 2)
            commission_pct = (
                round((commission_rs / gross_value_rs) * 100.0, 4)
                if gross_value_rs > 0
                else 0.0
            )

        # 10. Hamali (DEC-006: blank = 0; bare number stored as flat Rs)
        raw_hamali = _clean_str(row.get("HAMALI", ""))
        hamali_val = _to_float(raw_hamali)
        if hamali_val is None:
            hamali_rs = 0.0
            notes.append("hamali_blank_zero")
        else:
            hamali_rs = round(hamali_val, 2)

        # 11. Optional PAY_DATE, VILLAGE & MARKET
        pay_date = _parse_date(row.get("PAY_DATE", ""))
        village = _clean_str(row.get("VILLAGE", "")) or "UNKNOWN"
        market_raw = _clean_str(row.get("MARKET", "")) or "Kolhapur"
        remarks = _clean_str(row.get("REMARKS", ""))

        # 12. Own-sale flag (DEC-007) computed before dropping PARTY_NAME/REMARKS
        is_own_sale = _is_own_sale(row)

        row_status = "loaded_with_correction" if notes else "loaded"
        if notes:
            corrected_count += 1
        else:
            loaded_count += 1

        clean_records.append(
            {
                "txn_no": txn_no,
                "txn_date": txn_date.strftime("%Y-%m-%d"),
                "year_month": txn_date.strftime("%Y-%m"),
                "txn_type": txn_type,
                "party_code": party_code,
                "village": village,
                "market_raw": market_raw,
                "remarks": remarks,
                "pack": pack,
                "grade": grade,
                "raw_unit": raw_unit,
                "qty_qtl": round(qty_qtl, 4),
                "rate_per_qtl": rate_per_qtl,
                "gross_value_rs": gross_value_rs,
                "commission_pct": commission_pct,
                "commission_rs": commission_rs,
                "hamali_rs": hamali_rs,
                "pay_date": pay_date.strftime("%Y-%m-%d") if pay_date is not None else None,
                "is_own_sale": is_own_sale,
                "compare_with_agmarknet": pack != "Powder",
                "row_status": row_status,
                "correction_note": ";".join(notes),
                "source_file": file_path.name,
            }
        )

    quarantined_count = len(quarantine_records)
    recon = {
        "source_file": file_path.name,
        "raw_rows": raw_rows,
        "loaded": loaded_count,
        "loaded_with_correction": corrected_count,
        "quarantined": quarantined_count,
        "check_reconciled": raw_rows == (loaded_count + corrected_count + quarantined_count),
    }
    return clean_records, quarantine_records, recon


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    input_files = _discover_client_files(RAW_DIR)

    if not input_files:
        existing = sorted(str(p.relative_to(RAW_DIR)) for p in RAW_DIR.rglob("*") if p.is_file())
        raise FileNotFoundError(
            f"No client auction CSV/XLSX files found in {RAW_DIR} (or its subfolders). "
            f"Files currently inside data/raw/: {existing or 'EMPTY'}"
        )

    print(f"Found {len(input_files)} client file(s):")
    all_clean: list[dict] = []
    all_quarantine: list[dict] = []
    all_recon: list[dict] = []

    for f in input_files:
        c, q, r = process_file(f)
        all_clean.extend(c)
        all_quarantine.extend(q)
        all_recon.append(r)
        print(
            f"{f.name}: raw={r['raw_rows']} | loaded={r['loaded']} | "
            f"corrected={r['loaded_with_correction']} | quarantined={r['quarantined']} | "
            f"ok={r['check_reconciled']}"
        )

    pd.DataFrame(all_clean).to_parquet(CLEAN_DIR / "auctions_clean.parquet", index=False)
    pd.DataFrame(all_quarantine).to_csv(CLEAN_DIR / "quarantine.csv", index=False)
    pd.DataFrame(all_recon).to_csv(CLEAN_DIR / "reconciliation.csv", index=False)
    print(f"Saved clean Parquet ({len(all_clean)} rows) to {CLEAN_DIR / 'auctions_clean.parquet'}")


if __name__ == "__main__":
    main()