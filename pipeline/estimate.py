"""How many sales did empty shelves cost? Estimated from sales alone, because no shop can see what it did not sell.

A sold-out day only tells us that customers wanted AT LEAST what was sold. So each round:
  1. fill in every sold-out day with the average of what customers want on such a day, given that it was more than what was sold
  2. work out each product's normal day again, and how much busier month end, grant week and weekends are
and repeat until it settles. (The statistics name is expectation maximisation on censored data.)
"""
import numpy as np
import pandas as pd
from scipy.stats import norm

from clean import CLEAN, RAW
from world import segment

ROUNDS = 12


def main():
    d = pd.read_parquet(CLEAN / "shelf_days.parquet")
    p, s = pd.read_parquet(CLEAN / "products.parquet"), pd.read_parquet(CLEAN / "stores.parquet")
    days = pd.date_range(d.date.min(), d.date.max())
    at = ((d.date - days[0]).dt.days.to_numpy(), s.store.searchsorted(d.store.to_numpy()), p["product"].searchsorted(d["product"].to_numpy()))
    shape = (len(days), len(s), len(p))
    sold, out, seen = np.zeros(shape), np.zeros(shape, bool), np.zeros(shape, bool)
    sold[at], out[at], seen[at] = d.sold, d.sold_out, True
    seg, we = segment(days), np.isin(days.day_of_week, (4, 5)).astype(int)
    kind = seg * 2 + we                                              # six kinds of day
    month = (days.year - days[0].year) * 12 + days.month - days[0].month
    cat = p.category.astype("category").cat.codes.to_numpy()

    guess, busy, local = sold.copy(), np.ones((6, len(p))), np.ones((3, len(s)))
    spread = 0.1
    for _ in range(ROUNDS):
        lift = busy[kind][:, None, :] * local[seg][:, :, None]
        level = np.stack([(guess * seen)[month == m].sum(0) / np.maximum((lift * seen)[month == m].sum(0), 0.1) for m in range(month.max() + 1)])[month]
        mean = np.maximum(level * lift, 0.05)
        ok = seen & ~out
        spread = float(np.clip((((sold - mean) ** 2 - mean)[ok]).sum() / (mean[ok] ** 2).sum(), 0.01, 1))
        sd = np.sqrt(mean + spread * mean ** 2)
        z = (sold - 0.5 - mean) / sd
        above = mean + sd * np.exp(norm.logpdf(z) - norm.logsf(z))   # average demand, given it was at least what was sold
        guess = np.where(out, np.maximum(above, sold), sold)
        ratio = guess / np.maximum(level, 0.05)
        w = level * seen
        for k in range(6):
            for c in np.unique(cat):
                m = np.ix_(kind == k, range(len(s)), cat == c)
                busy[k, cat == c] = (guess * seen)[m].sum() / (w * local[seg][:, :, None])[m].sum()
        for g in (1, 2):
            m = seg == g
            local[g] = (guess * seen)[m].sum((0, 2)) / (w * busy[kind][:, None, :])[m].sum((0, 2))
    lost = np.where(seen & out, guess - sold, 0)
    d["lost_estimate"] = lost[at]
    d.to_parquet(CLEAN / "shelf_days_estimated.parquet", index=False)

    t = d[d.date >= "2026-08-01"].merge(pd.read_parquet(RAW / "answer_key.parquet"), on=["date", "store", "product"]).merge(p, on="product")
    t["real"], t["guess"] = (t.wanted - t.sold) * t.price, t.lost_estimate * t.price
    usual = d[~d.sold_out].groupby(["store", "product"]).sold.mean().rename("usual").reset_index()
    t = t.merge(usual, on=["store", "product"], how="left")
    t["simple"] = np.where(t.sold_out, (t.usual - t.sold).clip(lower=0), 0) * t.price      # the easy way: fill the gap with the usual day
    c = (t.groupby("category")[["real", "simple", "guess"]].sum() / 4e3).round(1).reset_index()
    (CLEAN.parent / "report").mkdir(exist_ok=True)
    c.to_parquet(CLEAN.parent / "report" / "estimate_check.parquet", index=False)
    real, simple, guess = c[["real", "simple", "guess"]].sum() / 1000
    print(f"estimate: lost sales a month, August to November: R{guess:.2f}m estimated, R{real:.2f}m in reality ({guess / real - 1:+.1%}). The easy way says R{simple:.2f}m ({simple / real - 1:+.1%})")


if __name__ == "__main__":
    main()
