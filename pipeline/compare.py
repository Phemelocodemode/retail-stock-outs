"""Replay the same customers and the same supplier under two ordering rules, and save the tables for Excel and Power BI.

The smarter rule's extra stock is chosen on April to July 2026, so that it ties up no more money than today's rule.
August to November 2026 is the test: those months were never used to choose anything.
"""
import numpy as np
import pandas as pd

from clean import CLEAN
from rules import SEG, WEEKEND, average_rule, calendar_rule
from world import CATEGORIES, DAYS, SEGMENTS, build, run_shelves

EXTRAS = [0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]
TODAY = 0.15
OUT = CLEAN.parent / "report"


def main():
    s, p, want, short = build()
    price, life, cat = p.price.values, p.life.values, p.category.values
    tune, test = (DAYS >= "2026-04-01") & (DAYS < "2026-08-01"), DAYS >= "2026-08-01"
    months = 4
    keep, rows, tuning = {}, [], {}
    for name, rule in (("Today", average_rule), ("Smarter", lambda e: calendar_rule(e, cat))):
        for e in EXTRAS:
            r = run_shelves(want, rule(e), short, life)
            tuning[name, e] = (r["close"][tune] * price).sum(2).sum(1).mean()
            keep[name, e] = r
            lost = want - r["sold"]
            for c in CATEGORIES:
                k = cat == c
                pick = lambda a: (a[test][:, :, k] * price[k]).sum()
                rows.append((name, round(e * 100), c, pick(r["close"]) / test.sum(), pick(lost) / months, pick(r["binned"]) / months, pick(want) / months,
                             int((r["close"][test][:, :, k] == 0).sum()), int(test.sum() * len(s) * k.sum())))
    best = max(e for e in EXTRAS if tuning["Smarter", e] <= tuning["Today", TODAY])
    now, new = keep["Today", TODAY], keep["Smarter", best]
    trade = pd.DataFrame(rows, columns=["rule", "extra", "category", "stock_r", "lost_r_month", "thrown_r_month", "wanted_r_month", "sold_out", "shelf_days"])

    # why did a shelf run dry? The first reason that fits
    n = len(DAYS)
    late = np.zeros(want.shape, bool)
    last = np.zeros(want.shape[1:], bool)
    for t in range(n):
        came = now["asked"][t] > 0
        last = np.where(came, now["got"][t] < 0.9 * now["asked"][t], last)
        late[t] = last
    seg, we = SEG[:, None, None], WEEKEND[:, None, None]
    why = np.where(late, 0, np.where(seg == 1, 1, np.where(seg == 2, 2, np.where(we == 1, 3, 4))))
    REASONS = ["Supplier sent too little", "Month end", "Grant week", "Friday or Saturday", "Any other day"]
    d, i, j = np.nonzero((want - now["sold"] > 0) & test[:, None, None])
    lost_rows = pd.DataFrame({"date": DAYS.values[d], "store": s.store.values[i], "product": p["product"].values[j], "reason": np.array(REASONS)[why[d, i, j]], "lost_r": ((want - now["sold"])[d, i, j] * price[j]).round(2)})

    cats = list(CATEGORIES)
    blocks = []
    for c in cats:
        k = cat == c
        f = lambda a: (a[test][:, :, k] * price[k]).sum(2)
        dd, ss = np.meshgrid(DAYS.values[test], s.store.values, indexing="ij")
        blocks.append(pd.DataFrame({"date": dd.ravel(), "store": ss.ravel(), "category": c, "products": int(k.sum()), "sold_out": (now["close"][test][:, :, k] == 0).sum(2).ravel(),
            "sold_out_smarter": (new["close"][test][:, :, k] == 0).sum(2).ravel(), "wanted_r": f(want).ravel().round(2), "lost_r": f(want - now["sold"]).ravel().round(2), "lost_smarter_r": f(want - new["sold"]).ravel().round(2)}))
    OUT.mkdir(parents=True, exist_ok=True)
    pd.concat(blocks).to_parquet(OUT / "shelves.parquet", index=False)
    lost_rows.to_parquet(OUT / "lost_sales.parquet", index=False)
    trade.round(2).to_parquet(OUT / "ordering.parquet", index=False)
    p[["product", "name", "category", "price"]].to_parquet(OUT / "products.parquet", index=False)
    s[["store", "town"]].to_parquet(OUT / "stores.parquet", index=False)
    pd.DataFrame({"category": cats, "place": range(1, len(cats) + 1)}).to_parquet(OUT / "categories.parquet", index=False)
    pd.DataFrame({"date": DAYS[test], "day": DAYS.day[test], "month": DAYS.strftime("%b %Y")[test], "kind": np.array(SEGMENTS)[SEG[test]]}).to_parquet(OUT / "dates.parquet", index=False)
    t = trade.groupby(["rule", "extra"])[["stock_r", "lost_r_month", "thrown_r_month", "wanted_r_month", "sold_out", "shelf_days"]].sum()
    t["sold_out_pct"] = 100 * t.sold_out / t.shelf_days
    (OUT / "chosen.txt").write_text(f"{best * 100:.0f}")
    a, b = t.loc[("Today", 15)], t.loc[("Smarter", round(best * 100))]
    print(f"compare: today loses R{a.lost_r_month / 1e6:.2f}m a month, smarter (+{best:.0%} extra) R{b.lost_r_month / 1e6:.2f}m ({b.lost_r_month / a.lost_r_month - 1:+.0%}); stock R{a.stock_r / 1e6:.2f}m -> R{b.stock_r / 1e6:.2f}m; thrown away R{a.thrown_r_month / 1e6:.2f}m -> R{b.thrown_r_month / 1e6:.2f}m")
    return t, lost_rows, s, cats, trade


if __name__ == "__main__":
    t, l, s, cats, trade = main()
    if "-v" in __import__("sys").argv:
        print((t.div([1e6, 1e6, 1e6, 1e6, 1, 1, 1])).round(2)[["stock_r", "lost_r_month", "thrown_r_month", "sold_out_pct"]])
        print((l.groupby("reason").lost_r.sum() / 4e6).round(2), (l.merge(s, on="store").groupby("town").lost_r.sum() / 4e3).sort_values().round(0).iloc[[0, 1, 2, 15, -4, -3, -2, -1]])
        x = trade[(trade.rule == "Today") & (trade.extra == 15)].set_index("category").lost_r_month; print(x.round(-3))
