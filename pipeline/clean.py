"""Clean the monthly files into one table, one row per day, store and product, and check that every row is accounted for."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW, CLEAN = ROOT / "data" / "raw", ROOT / "data" / "clean"
KEY = ["date", "store", "product"]


def main():
    parts = []
    for f in sorted(RAW.glob("shelf_*.csv")):
        d = pd.read_csv(f, dtype={"date": "string", "product": "string"})
        d["date"] = pd.to_datetime(d.date, format="%d/%m/%Y" if "/" in d.date.iloc[0] else "%Y-%m-%d")
        assert (d.date.dt.strftime("%Y-%m") == f.stem[-7:]).all(), f"{f.name} holds days from another month"   # day and month swapped?
        parts.append(d)
    d = pd.concat(parts, ignore_index=True)
    received = len(d)
    d["product"] = d["product"].str.upper().str.replace("-", "", regex=False)
    d = d.drop_duplicates()
    assert not d.duplicated(KEY).any(), "two different rows for the same store, product and day"
    negative = int((d.closing_stock < 0).sum())
    d["closing_stock"] = d.closing_stock.clip(lower=0)
    d["sold_out"] = d.closing_stock == 0
    products = pd.read_csv(RAW / "products.csv")
    products["price"] = products.price.str.lstrip("R").astype(float)
    stores = pd.read_csv(RAW / "stores.csv")
    assert set(d["product"]) == set(products["product"]) and set(d.store) == set(stores.store)
    CLEAN.mkdir(parents=True, exist_ok=True)
    d.sort_values(KEY).to_parquet(CLEAN / "shelf_days.parquet", index=False)
    products.to_parquet(CLEAN / "products.parquet", index=False)
    stores.to_parquet(CLEAN / "stores.parquet", index=False)

    full = d.date.nunique() * len(stores) * len(products)
    got = {"rows": len(d), "repeated_rows": received - len(d), "store_days_missing": (full - len(d)) // len(products), "negative_counts": negative, "units_sold": int(d.sold.sum())}
    want = json.loads((RAW / "manifest.json").read_text())
    assert got == want, f"totals do not match: {got} against {want}"
    print("clean:", got)


if __name__ == "__main__":
    main()
