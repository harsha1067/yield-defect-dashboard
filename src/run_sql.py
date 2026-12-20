"""Load the raw CSV files into SQLite, run the SQL, and save every result.

Steps:
  1. Load data/raw/*.csv into raw_* tables in data/line_yield.db
  2. Run sql/01_clean.sql (builds the clean tables)
  3. Run every "-- name: <result>" query in sql/02-05 and save results/<result>.csv
  4. Stop with an error if any data-quality assertion fails

Usage:  python src/run_sql.py
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "line_yield.db"
SQL = ROOT / "sql"
RESULTS = ROOT / "results"

RAW_TABLES = {
    "raw_test_results": "test_results.csv",
    "raw_units": "units.csv",
    "raw_products": "products.csv",
    "raw_defect_codes": "defect_codes.csv",
}


def connect() -> sqlite3.Connection:
    return sqlite3.connect(DB)


def load_raw(con: sqlite3.Connection) -> None:
    for table, file in RAW_TABLES.items():
        # Read everything as text: the SQL does the typing, as it would on a real import.
        df = pd.read_csv(RAW / file, dtype=str, keep_default_na=False, na_values=[""])
        df.to_sql(table, con, if_exists="replace", index=False)


def named_queries(path: Path) -> dict[str, str]:
    """Split a .sql file on '-- name: <name>' markers."""
    parts = re.split(r"^-- name:\s*(\w+)\s*$", path.read_text(), flags=re.M)
    return {parts[i]: parts[i + 1].strip().rstrip(";") for i in range(1, len(parts), 2)}


def run() -> dict[str, pd.DataFrame]:
    DB.unlink(missing_ok=True)
    RESULTS.mkdir(exist_ok=True)
    out: dict[str, pd.DataFrame] = {}
    with connect() as con:
        load_raw(con)
        con.executescript((SQL / "01_clean.sql").read_text())
        for file in sorted(SQL.glob("0[2-5]_*.sql")):
            for name, query in named_queries(file).items():
                df = pd.read_sql_query(query, con)
                df.to_csv(RESULTS / f"{name}.csv", index=False)
                out[name] = df
    bad = out["data_quality_assertions"].query("bad_rows > 0")
    if not bad.empty:
        raise SystemExit(f"Data-quality assertions failed:\n{bad.to_string(index=False)}")
    return out


if __name__ == "__main__":
    results = run()
    pd.set_option("display.width", 140)
    for name in ["data_quality_log", "kpi_summary", "yield_by_station", "rty_by_product",
                 "night_shift_check", "ict_fixture_retest", "golden_board_failures"]:
        print(f"\n== {name}")
        print(results[name].to_string(index=False))
    print(f"\nSaved {len(results)} result tables to {RESULTS.relative_to(ROOT)}/")
