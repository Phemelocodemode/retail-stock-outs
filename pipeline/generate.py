"""Write the files a head office would get from its stores: one messy CSV a month, plus the product and store lists.

The mess is on purpose: two date styles, three ways to write a product code, prices with an R, repeated rows,
negative stock counts, and days when a store's tills did not send anything.
answer_key.parquet holds what customers really wanted. The pipeline uses it only to mark the estimate.
"""
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from rules import average_rule
from world import DAYS, SEED, build, run_shelves

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def main():
    s, p, want, short = build()
    run = run_shelves(want, average_rule(0.15), short, p.life.values)
    shutil.rmtree(RAW, ignore_errors=True)
    RAW.mkdir(parents=True)
    n, S, P = want.shape
    d, st, pr = np.meshgrid(np.arange(n), np.arange(S), np.arange(P), indexing="ij")
    df = pd.DataFrame({"date": DAYS.values[d.ravel()], "store": s.store.values[st.ravel()], "product": p["product"].values[pr.ravel()],
                       **{k: run[a].ravel().astype(int) for k, a in (("delivered", "got"), ("sold", "sold"), ("thrown_away", "binned"), ("closing_stock", "close"))}})
    key = df[["date", "store", "product"]].assign(wanted=want.ravel())
    key[key.date >= "2026-08-01"].to_parquet(RAW / "answer_key.parquet", index=False)

    rng = np.random.default_rng(SEED + 1)
    offline = rng.random((n, S)) < 0.004
    df = df[~offline[d.ravel(), st.ravel()]]
    odd = (rng.random(len(df)) < 0.002) & (df.closing_stock == 0)
    df.loc[odd, "closing_stock"] = -rng.integers(1, 4, odd.sum())            # sold more than the system thought it had
    style = rng.choice(3, len(df), p=[0.9, 0.06, 0.04])
    code = df["product"].to_numpy()
    df["product"] = np.where(style == 0, code, np.where(style == 1, np.char.lower(code.astype(str)), np.char.replace(code.astype(str), "P", "P-")))
    repeats = 0
    for m, g in df.groupby(df.date.dt.to_period("M")):
        again = g.sample(frac=0.003, random_state=m.month)
        repeats += len(again)
        fmt = "%d/%m/%Y" if m.month % 2 else "%Y-%m-%d"                      # the export changes style every month
        pd.concat([g, again]).assign(date=lambda x: x.date.dt.strftime(fmt)).to_csv(RAW / f"shelf_{m}.csv", index=False)
    p.assign(price=[f"R{v:.2f}" for v in p.price])[["product", "name", "category", "price", "life"]].rename(columns={"life": "shelf_life_days"}).to_csv(RAW / "products.csv", index=False)
    s[["store", "town"]].to_csv(RAW / "stores.csv", index=False)
    manifest = {"rows": int(len(df)), "repeated_rows": int(repeats), "store_days_missing": int(offline.sum()), "negative_counts": int(odd.sum()), "units_sold": int(df.sold.sum())}
    (RAW / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print("generate:", manifest)


if __name__ == "__main__":
    main()
