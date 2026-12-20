"""Export the star schema in sql/06_powerbi_model.sql to powerbi/data/*.csv.

Usage:  python src/export_powerbi.py     (run src/run_sql.py first)
"""

from __future__ import annotations

import pandas as pd

from run_sql import DB, ROOT, SQL, connect, named_queries

OUT = ROOT / "powerbi" / "data"


def main() -> None:
    if not DB.exists():
        raise SystemExit("Run src/run_sql.py first to build data/line_yield.db")
    OUT.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        for name, query in named_queries(SQL / "06_powerbi_model.sql").items():
            df = pd.read_sql_query(query, con)
            df.to_csv(OUT / f"{name}.csv", index=False)
            print(f"{name:<18} {len(df):>7,} rows")


if __name__ == "__main__":
    main()
