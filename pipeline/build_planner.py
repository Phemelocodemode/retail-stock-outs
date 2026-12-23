"""Build the Excel order planner. Everything a store manager may change is a live formula, not a pasted number."""
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

from clean import CLEAN, ROOT
from rules import learn
from world import CATEGORIES, DAYS

INK, GREEN, ORANGE, LIGHT, INPUT, GREY = "17322A", "0E8A5F", "E8590C", "E6F4EC", "FFF3BF", "5F7A70"
fill = lambda c: PatternFill("solid", fgColor=c)
font = lambda size=11, bold=False, color=INK: Font(name="Segoe UI", size=size, bold=bold, color=color)
LINE = Border(bottom=Side(style="thin", color="D5E3DB"))
RAND, UNITS = '"R" #,##0', "#,##0"


def head(ws, row, names, first=1):
    for i, n in enumerate(names, first):
        c = ws.cell(row, i, n)
        c.font, c.fill, c.alignment = font(10, True, "FFFFFF"), fill(GREEN), Alignment(wrap_text=True, vertical="center", horizontal="left" if i < first + 2 else "center")
    ws.row_dimensions[row].height = 34


def title(ws, text, sub):
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A2"] = text, sub
    ws["A1"].font, ws["A2"].font = font(20, True), font(11, color=GREY)
    ws.row_dimensions[1].height = 32


def facts():
    """The last order day: what is on the shelf, and each product's normal day, from the cleaned files only."""
    d = pd.read_parquet(CLEAN / "shelf_days.parquet")
    p, s = pd.read_parquet(CLEAN / "products.parquet"), pd.read_parquet(CLEAN / "stores.parquet")
    at = ((d.date - DAYS[0]).dt.days.to_numpy(), s.store.searchsorted(d.store.to_numpy()), p["product"].searchsorted(d["product"].to_numpy()))
    shape = (len(DAYS), len(s), len(p))
    sold, skip, close = np.zeros(shape), np.ones(shape, bool), np.full(shape, np.nan)     # a day that was not sent is skipped
    sold[at], skip[at], close[at] = d.sold, d.sold_out, d.closing_stock
    sent = ~np.isnan(close).any(2)                                                        # day x store
    back = sent[::-1].argmax(0)                                                           # days since the last count
    assert back.max() <= 7, "a store has not sent a count for over a week"
    count = close[len(DAYS) - 1 - back, np.arange(len(s))]
    n = 364
    level, busy = learn(sold[-n:], skip[-n:], p.category.values, len(DAYS) - n)
    return s, p, level, busy, count, DAYS[len(DAYS) - 1 - back]


def main():
    s, p, level, busy, stock, counted = facts()
    cats = list(CATEGORIES)
    wb = Workbook()
    order, shops, cal, data = wb.active, wb.create_sheet("All stores"), wb.create_sheet("Busy days"), wb.create_sheet("Data")
    order.title = "Order"
    rows = len(s) * len(p)

    # ---------------------------------------------------------------- Busy days
    title(cal, "How busy is each kind of day?", "1.00 is a normal day for that product. Learned from days when the shelf did not run dry. Yellow cells can be changed.")
    head(cal, 4, ["Category", "Ordinary day", "Ordinary Fri or Sat", "Month end", "Month end Fri or Sat", "Grant week", "Grant week Fri or Sat"])
    first = [p.index[p.category == c][0] for c in cats]
    for r, (c, k) in enumerate(zip(cats, first), 5):
        cal.cell(r, 1, c)
        for i in range(6):
            x = cal.cell(r, 2 + i, float(busy[i // 2, i % 2, k]))
            x.fill, x.number_format = fill(INPUT), "0.00"
    cal["A14"] = "The days this order must last for"
    cal["A14"].font = font(14, True)
    head(cal, 16, ["Date", "Weekday", "Kind of day", "Column to use"])
    for i in range(7):
        r = 17 + i
        cal.cell(r, 1, f"=Order!$C$5+{i + 1}").number_format = "d mmm yyyy"
        cal.cell(r, 2, f'=TEXT(A{r},"dddd")')
        cal.cell(r, 3, f'=IF(OR(DAY(A{r})>=25,DAY(A{r})=1),"Month end",IF(DAY(A{r})<=7,"Grant week","Ordinary day"))')
        cal.cell(r, 4, f'=IF({i + 1}>Order!$C$7,0,MATCH(C{r},{{"Ordinary day","Month end","Grant week"}},0)*2-1+IF(OR(WEEKDAY(A{r},2)=5,WEEKDAY(A{r},2)=6),1,0))')
    cal["A26"] = "How many normal days of stock is that?"
    cal["A26"].font = font(14, True)
    head(cal, 28, ["Category", "Normal days"] + [f"Day {i + 1}" for i in range(7)])
    for r, c in enumerate(cats, 29):
        cal.cell(r, 1, c)
        cal.cell(r, 2, f"=SUM(C{r}:I{r})").number_format = "0.00"
        for i in range(7):
            cal.cell(r, 3 + i, f"=IF($D${17 + i}=0,0,INDEX($B${r - 24}:$G${r - 24},$D${17 + i}))").number_format = "0.00"

    # ---------------------------------------------------------------- Data
    head(data, 1, ["Key", "Town", "Code", "Product", "Category", "Price", "Sells on a normal day", "On the shelf now", "Needed", "Suggested order", "Order value"])
    r = 1
    for i, town in enumerate(s.town):
        for j, q in enumerate(p.itertuples()):
            r += 1
            for c, v in enumerate([f"{town}|{q.product}", town, q.product, q.name, q.category, q.price, float(level[i, j]), int(stock[i, j]),
                                   f"=G{r}*INDEX('Busy days'!$B$29:$B$35,MATCH(E{r},'Busy days'!$A$29:$A$35,0))", f"=MAX(0,ROUNDUP(ROUND(I{r}*(1+Order!$C$6),6),0)-H{r})", f"=J{r}*F{r}"], 1):
                data.cell(r, c, v)
            data.cell(r, 6).number_format, data.cell(r, 7).number_format, data.cell(r, 9).number_format, data.cell(r, 11).number_format = '"R" #,##0.00', "0.0", "0.0", RAND
    last = r
    data.freeze_panes, data.auto_filter.ref = "A2", f"A1:K{last}"
    R = lambda c: f"Data!${c}$2:${c}${last}"

    # ---------------------------------------------------------------- Order
    title(order, "What must I order today?", "Pick your store. Yellow cells are yours to change. The rest works itself out.")
    for r, (a, v, f) in enumerate([("Store", "Soweto", None), ("Order day", DAYS[-1].to_pydatetime(), "dddd d mmmm yyyy"), ("Extra, to be safe", 0.10, "0%"), ("Days it must last", '=IF(WEEKDAY(C5,2)=1,5,6)', "0")], 4):
        order.cell(r, 1, a).font = font(11, True)
        c = order.cell(r, 3, v)
        order.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        c.font, c.alignment = font(12, True), Alignment(horizontal="left")
        if f: c.number_format = f
        if r in (4, 5, 6): c.fill = order.cell(r, 4).fill = fill(INPUT)
    pick = DataValidation(type="list", formula1="='All stores'!$A$5:$A$34", showErrorMessage=True, errorTitle="Store", error="Pick a store from the list.")
    pct = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", showErrorMessage=True, errorTitle="Extra", error="Use a percentage from 0% to 100%.")
    mine = DataValidation(type="whole", operator="between", formula1="-9999", formula2="9999", showErrorMessage=True, errorTitle="My change", error="Use a whole number, such as 20 or -15.")
    day = DataValidation(type="custom", formula1="=OR(WEEKDAY(C5,2)=1,WEEKDAY(C5,2)=4)", showErrorMessage=True, errorTitle="Order day", error="Orders go in on Mondays and Thursdays.")
    for v, where in ((pick, "C4"), (day, "C5"), (pct, "C6"), (mine, "H11:H60")):
        order.add_data_validation(v)
        v.add(where)
    for col, label, f, form in ((6, "Order total", "=SUM(K11:K60)", RAND), (8, "Products to order", '=COUNTIF(I11:I60,">0")', "0"), (10, "Sold out right now", '=COUNTIF(E11:E60,0)', "0")):
        order.merge_cells(start_row=4, start_column=col, end_row=4, end_column=col + 1)
        order.merge_cells(start_row=5, start_column=col, end_row=6, end_column=col + 1)
        for rr in (4, 5, 6):
            for cc in (col, col + 1): order.cell(rr, cc).fill = fill(LIGHT)
        order.cell(4, col, label).font = font(10, color=GREY)
        c = order.cell(5, col, f)
        c.font, c.number_format, c.alignment = font(20, True, ORANGE if col == 10 else GREEN), form, Alignment(vertical="center", horizontal="left")
    order["A8"] = '="Must last from "&TEXT(C5+1,"d mmm")&" to "&TEXT(C5+C7,"d mmm")&": "&COUNTIF(OFFSET(\'Busy days\'!C17,0,0,C7,1),"Month end")&" month-end and "&COUNTIF(OFFSET(\'Busy days\'!C17,0,0,C7,1),"Grant week")&" grant-week days"'
    order["A8"].font = font(11, True, ORANGE)
    order["A9"] = "=IF(INDEX('All stores'!$F$5:$F$34,MATCH(C4,'All stores'!$A$5:$A$34,0))<DATE(2026,11,30),\"Careful: this store did not send its latest stock count. These counts are from \"&TEXT(INDEX('All stores'!$F$5:$F$34,MATCH(C4,'All stores'!$A$5:$A$34,0)),\"d mmmm\")&\", so check the shelf first.\",\"\")"
    order["A9"].font = font(11, True, "C92A2A")
    head(order, 10, ["Code", "Product", "Category", "Sells on a normal day", "On the shelf now", "Needed", "Suggested", "My change", "ORDER", "Price", "Cost"])
    for i, q in enumerate(p.itertuples()):
        r = 11 + i
        look = lambda c: f"=INDEX({R(c)},MATCH($C$4&\"|\"&$A{r},{R('A')},0))"
        for c, v, f in ((1, q.product, None), (2, look("D"), None), (3, look("E"), None), (4, look("G"), "0.0"), (5, look("H"), UNITS), (6, look("I"), UNITS), (7, look("J"), UNITS), (8, None, "+0;-0;0"), (9, f"=MAX(0,G{r}+H{r})", UNITS), (10, look("F"), '"R" #,##0.00'), (11, f"=I{r}*J{r}", RAND)):
            x = order.cell(r, c, v)
            x.font, x.border = font(11, c == 9), LINE
            if f: x.number_format = f
            if c == 8: x.fill = fill(INPUT)
            if c > 3: x.alignment = Alignment(horizontal="right")
    order.conditional_formatting.add("E11:E60", CellIsRule(operator="equal", formula=["0"], font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", bgColor=ORANGE)))
    order.conditional_formatting.add("I11:I60", DataBarRule("num", 0, "max", color="8FD3B6"))
    order.freeze_panes = "C11"
    for c, w in zip("ABCDEFGHIJK", (9, 24, 20, 13, 12, 11, 12, 12, 15, 12, 14)): order.column_dimensions[c].width = w
    order.page_setup.orientation, order.page_setup.fitToWidth, order.page_setup.fitToHeight = "portrait", 1, 0
    order.sheet_properties.pageSetUpPr.fitToPage = True
    order.print_title_rows = "10:10"

    # ---------------------------------------------------------------- All stores
    title(shops, "All stores: today's orders", "Uses the same order day and extra as the Order sheet. Hand changes on that sheet are not included.")
    head(shops, 4, ["Store", "Order value", "Units", "Sold out right now", "Value on the shelf", "Stock counted on"])
    for r, town in enumerate(s.town, 5):
        for c, (v, f) in enumerate([(town, None), (f"=SUMIFS({R('K')},{R('B')},A{r})", RAND), (f"=SUMIFS({R('J')},{R('B')},A{r})", UNITS), (f"=COUNTIFS({R('B')},A{r},{R('H')},0)", "0"), (f"=SUMPRODUCT(({R('B')}=A{r})*{R('H')}*{R('F')})", RAND), (counted[r - 5].to_pydatetime(), "d mmm yyyy")], 1):
            x = shops.cell(r, c, v)
            x.border = LINE
            if f: x.number_format = f
    shops["A35"] = "All 30 stores"
    for c in "BCDE": shops[f"{c}35"] = f"=SUM({c}5:{c}34)"
    for c, f in zip("ABCDE", (None, RAND, UNITS, "0", RAND)):
        shops[f"{c}35"].fill = fill(LIGHT)
        if f: shops[f"{c}35"].number_format = f
    shops.conditional_formatting.add("A5:F34", FormulaRule(formula=["$A5=Order!$C$4"], fill=PatternFill("solid", bgColor=INPUT)))
    shops.freeze_panes = "B5"
    ch = BarChart()
    ch.type, ch.title, ch.legend, ch.height, ch.width, ch.gapWidth = "bar", "Order value by store", None, 16, 17, 40
    ch.add_data(Reference(shops, min_col=2, min_row=5, max_row=34)); ch.set_categories(Reference(shops, min_col=1, min_row=5, max_row=34))
    ch.series[0].graphicalProperties.solidFill = GREEN
    ch.y_axis.numFmt, ch.y_axis.delete, ch.x_axis.delete, ch.x_axis.scaling.orientation = '"R" #,##0', False, False, "maxMin"
    shops.add_chart(ch, "H4")

    for ws, widths in ((shops, (20, 15, 11, 13, 16, 16)), (cal, (24, 14, 14, 14, 14, 14, 14, 10, 10)), (data, (20, 18, 8, 24, 21, 11, 13, 12, 11, 12, 13))):
        for i, w in enumerate(widths, 1): ws.column_dimensions[L(i)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if c.value is not None and c.font.name != "Segoe UI": c.font = font(10 if ws is data else 11, c.row == 35 and ws is shops)
    for ws, c in ((order, ORANGE), (shops, GREEN), (cal, "FFBE9C"), (data, "A9BDB4")): ws.sheet_properties.tabColor = c
    wb.properties.creator = "Phemelocodemode"
    out = ROOT / "excel" / "order_planner.xlsx"
    out.parent.mkdir(exist_ok=True)
    wb.save(out)

    # the same order worked out in Python, to check the workbook against
    from rules import SEG, WEEKEND
    from world import cover, segment
    ahead = pd.date_range(DAYS[-1] + pd.Timedelta(days=1), periods=len(cover(len(DAYS) - 1)))
    need = sum(level * busy[a, b] for a, b in zip(segment(ahead), np.isin(ahead.day_of_week, (4, 5)).astype(int)))
    want = np.maximum(np.ceil(np.round(need * 1.10, 6)) - stock, 0)
    pd.DataFrame({"town": np.repeat(s.town.values, len(p)), "product": np.tile(p["product"].values, len(s)), "order": want.ravel()}).to_csv(CLEAN / "planner_check.csv", index=False)
    print(f"planner: {out.name} written, {rows:,} store products, orders worth R{(want * p.price.values).sum() / 1e6:.2f}m")


if __name__ == "__main__":
    main()
