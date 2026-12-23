"""Test the results and write analysis/results.md. Any failed test stops the run."""
import shutil
import subprocess

import numpy as np
import openpyxl
import pandas as pd

from clean import CLEAN, ROOT
from compare import OUT, TODAY
from rules import average_rule, calendar_rule
from world import DAYS, build, run_shelves


def check(name, ok):
    print(("ok    " if ok else "FAILED ") + name)
    if not ok:
        raise SystemExit(1)


def table(df):
    return "\n".join(["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)] + ["| " + " | ".join(map(str, r)) + " |" for r in df.itertuples(index=False)])


def main():
    read = lambda n: pd.read_parquet(OUT / f"{n}.parquet")
    shelves, lost, order, est, stores, products = map(read, ("shelves", "lost_sales", "ordering", "estimate_check", "stores", "products"))
    best = int((OUT / "chosen.txt").read_text())
    s, p, want, short = build()
    price, life, cat = p.price.values, p.life.values, p.category.values

    # the rules may not look ahead: triple the customers from 1 November, and nothing before that day may change
    cut = int((DAYS < "2026-11-01").sum())
    louder = want.copy()
    louder[cut:] *= 3
    for name, rule in (("today's rule", lambda: average_rule(TODAY)), ("the smarter rule", lambda: calendar_rule(best / 100, cat))):
        a, b = run_shelves(want, rule(), short, life), run_shelves(louder, rule(), short, life)
        check(f"{name} never looks ahead", np.array_equal(a["asked"][:cut], b["asked"][:cut]) and np.array_equal(a["sold"][:cut], b["sold"][:cut]))
        check(f"{name}: nobody buys what is not there", (a["sold"] <= want).all() and (a["close"] >= 0).all())

    pick = lambda r, e: order[(order.rule == r) & (order.extra == e)].sum(numeric_only=True)
    now, new = pick("Today", round(TODAY * 100)), pick("Smarter", best)
    check("lost sales agree in all three tables", abs(shelves.lost_r.sum() - lost.lost_r.sum()) < 1 and abs(shelves.lost_r.sum() / 4 - now.lost_r_month) < 1)
    check("smarter orders lose fewer sales, with no more stock and no more waste", new.lost_r_month < now.lost_r_month and new.stock_r <= now.stock_r and new.thrown_r_month <= now.thrown_r_month)
    real, guess, easy = est[["real", "guess", "simple"]].sum()
    check("the estimate is within 5% of the truth", abs(guess / real - 1) < 0.05)

    # the workbook: let LibreOffice work out every formula (if it is installed), then compare with Python
    office = shutil.which("soffice")
    if office:
        subprocess.run([office, "--headless", "--convert-to", "xlsx", "--outdir", str(CLEAN), str(ROOT / "excel/order_planner.xlsx")], check=True, capture_output=True, timeout=240)
        book = openpyxl.load_workbook(CLEAN / "order_planner.xlsx", data_only=True)
        got = pd.DataFrame([(r[1], r[2], r[9]) for r in book["Data"].iter_rows(min_row=2, values_only=True)], columns=["town", "product", "excel"])
        both = got.merge(pd.read_csv(CLEAN / "planner_check.csv"), on=["town", "product"])
        check(f"all {len(both):,} orders in the workbook equal the Python orders", len(both) == len(s) * len(p) and (both.excel == both.order).all())
        check("no formula in the workbook gives an error", not any(isinstance(c, str) and c.startswith("#") for ws in book for r in ws.iter_rows(values_only=True) for c in r))
    else:
        print("skip  the workbook formulas (LibreOffice is not installed)")

    m = lambda v: f"R{v / 1e6:.2f}m"
    rules = pd.DataFrame([(n, m(x.lost_r_month), m(x.stock_r), m(x.thrown_r_month), f"{100 * x.sold_out / x.shelf_days:.1f}%") for n, x in ((f"Today: average + {TODAY:.0%}", now), (f"Smarter: knows the calendar + {best}%", new))],
                         columns=["Way of ordering", "Lost sales a month", "Stock held", "Thrown away a month", "Products sold out at closing"])
    why = lost.groupby("reason").lost_r.sum().sort_values(ascending=False)
    why = pd.DataFrame({"Reason": why.index, "Lost sales a month": [m(v / 4) for v in why], "Share": [f"{v:.0%}" for v in why / why.sum()]})
    g = shelves.groupby("store")[["lost_r", "wanted_r"]].sum()
    g = (100 * g.lost_r / g.wanted_r).rename("x").reset_index().merge(stores, on="store").sort_values("x", ascending=False)
    shop = pd.DataFrame({"Store": g.town, "Lost out of every R100": [f"R{v:.1f}" for v in g.x]})
    top = lost.merge(products, on="product").groupby("name").lost_r.sum().nlargest(5)
    top = pd.DataFrame({"Product": top.index, "Lost sales a month": [f"R{v / 4e3:.0f}k" for v in top]})
    ways = pd.DataFrame([("What really happened", m(real * 1000), ""), ("My estimate, from sales alone", m(guess * 1000), f"{guess / real - 1:+.1%}"), ("The easy way: fill in a usual day", m(easy * 1000), f"{easy / real - 1:+.1%}")], columns=["", "Lost sales a month", "Miss"])
    (ROOT / "analysis/results.md").write_text(f"""# Results

Written by `pipeline/check_results.py`. Test months: August to November 2026.

## Does smarter ordering work?

{table(rules)}

## Can lost sales be seen from sales alone?

{table(ways)}

A few store-days never arrived. They are left out here, so the true figure is slightly lower than in the first table.

## Why was the shelf empty?

{table(why)}

## Products that lose the most

{table(top)}

## Is it one bad store?

{table(shop)}
""", encoding="utf-8", newline="\n")
    print("results: analysis/results.md written")


if __name__ == "__main__":
    main()
