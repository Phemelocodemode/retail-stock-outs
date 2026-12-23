# Retail stock-outs: how much does an empty shelf cost, and can better orders fix it?

Sales data has a blind spot. When a product is sold out, the till records nothing, so the lost sale never shows up in
any report. This project works out what 30 made-up South African supermarkets lose that way, why it happens, and what
to order instead. It ends in two tools: an **Excel order planner** for a store manager and a **Power BI report** for
head office.

**The data is synthetic.** `pipeline/world.py` invents every store, customer and delivery. No real retailer is
involved. Built with AI assistance (Claude Code).

![Power BI: what is missing from the shelf](docs/report-page-1.png)

## The main findings

**1. Empty shelves cost R3.5 million a month, and it peaks when people get paid.** On the 29th, R12 of every R100 that
customers want to spend is lost. In the middle of the month it is about R1.

**2. No single store is to blame.** The worst store loses R4.8 per R100 and the best R3.1. Paydays and grant week cause
58% of the loss, and suppliers sending too little cause 38%.

**3. Smarter orders win back R1.2 million a month, with less stock.** Both ways of ordering were replayed on the same
customers and the same deliveries:

| Way of ordering | Lost sales a month | Stock held | Food thrown away a month |
|---|---|---|---|
| Today: 28-day average + 15% | R3.52m | R8.33m | R2.53m |
| Smarter: knows the calendar + 10% | R2.28m | R7.88m | R2.43m |

**4. A shop can see its lost sales without asking anyone.** From sales alone I estimated R3.45m a month. The truth was
R3.49m. The easy way, filling in a usual day, finds only R2.15m, because shelves run empty on the busiest days.

All results: [analysis/results.md](analysis/results.md)

## The Excel order planner

[`excel/order_planner.xlsx`](excel/order_planner.xlsx): pick a store and it says what to order today. The yellow cells
can be changed: the order day, how much extra to keep, how busy each kind of day is, and any single line by hand.
Every number that follows is a live formula. There are no macros.

![Excel order planner](docs/excel-planner.png)

If a store did not send its latest stock count, the planner uses the last one and warns the manager to check the shelf.

## The Power BI report

[`powerbi/StockOuts.pbip`](powerbi/) has three pages, and clicking a bar filters the page. The shelves, shops and till
slips are drawn by DAX measures, with no custom visuals.

![Power BI: who is to blame](docs/report-page-2.png)
![Power BI: smarter orders](docs/report-page-3.png)

To open it, run the pipeline first. Then go to **Transform data > Edit parameters**, set `DataFolder` to the full path
of your `data\report` folder, and press **Refresh**.

## How it works

```
monthly CSV files -> clean -> estimate the lost sales -> replay two ways of ordering -> Excel planner + Power BI
```

| File | What it does |
|---|---|
| `generate.py` | Writes 17 monthly files (773,600 rows) with real-life mess: mixed date styles, repeated rows, negative counts, missing days |
| `clean.py` | Fixes them, and stops if any total differs from what was sent |
| `estimate.py` | Estimates what customers wanted on days when the shelf ran dry |
| `rules.py` | The two ways of ordering |
| `compare.py` | Replays both on the same customers |
| `build_planner.py` | Builds the workbook |
| `check_results.py` | Tests everything and writes the results |

Three parts worth a look:

- **Sold-out days are a minimum, not a fact.** Selling 40 bags and running out means people wanted 40 *or more*. The
  estimate treats those days that way (an EM estimate for censored data) instead of dropping them.
- **The comparison is fair.** The 10% extra was chosen on April to July, so that smarter orders tie up no more money
  than today's. August to November was kept for the test.
- **The rules can't peek.** A test triples the customers from 1 November and proves that no earlier order changes.

## Limits

- I wrote the data generator, so paydays are more regular than in real life. Expect a smaller gain in a real shop.
- The replay knows what customers wanted. A real shop only has the estimate, which is why finding 4 matters.
- The estimate was checked on made-up customers. A real shop should test it by counting a few shelves by hand.
- Customers who find a gap often buy another brand. Here that sale counts as lost, so the total is on the high side.

## Run it

Tested with Python 3.13. It takes about a minute.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```
