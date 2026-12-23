"""The made-up supermarket chain: what customers want each day, and what happens on the shelf under an ordering rule.

Everything is invented. True demand is known here only because we invent it. A real shop sees sales, never demand.
"""
import numpy as np
import pandas as pd

SEED = 4127
DAYS = pd.date_range("2025-07-01", "2026-11-30")
N_STORES = 30
# category: products, units a day in an average store, price range, lift at month end, lift in grant week, weekend lift, shelf life in days
CATEGORIES = {
    "Maize meal & rice": (6, 26, (45, 190), 1.75, 1.55, 1.10, 365),
    "Bread & milk":      (6, 60, (17, 38), 1.10, 1.08, 1.15, 5),
    "Cooking oil & tins": (8, 18, (18, 110), 1.60, 1.40, 1.10, 365),
    "Meat & chicken":    (7, 22, (55, 180), 1.55, 1.30, 1.45, 7),
    "Cold drinks":       (8, 30, (12, 32), 1.30, 1.12, 1.55, 200),
    "Baby & toiletries": (8, 11, (25, 260), 1.50, 1.45, 1.05, 365),
    "Snacks & sweets":   (7, 24, (8, 45), 1.25, 1.15, 1.40, 120),
}
TOWNS = ["Soweto", "Mamelodi", "Tembisa", "Katlehong", "Vosloorus", "Alexandra", "Soshanguve", "Midrand", "Benoni", "Randburg", "Umlazi", "KwaMashu", "Pinetown",
         "Newcastle", "Richards Bay", "Khayelitsha", "Mitchells Plain", "Bellville", "Paarl", "George", "Mdantsane", "Gqeberha", "Mthatha", "Polokwane", "Tzaneen",
         "Mbombela", "Emalahleni", "Rustenburg", "Mahikeng", "Bloemfontein"]
NAMES = {
    "Maize meal & rice": ["Maize meal 10 kg", "Maize meal 5 kg", "Rice 10 kg", "Rice 2 kg", "Samp 5 kg", "Cake flour 5 kg"],
    "Bread & milk": ["White bread", "Brown bread", "Fresh milk 2 L", "Fresh milk 1 L", "Amasi 2 L", "Bread rolls 6s"],
    "Cooking oil & tins": ["Sunflower oil 2 L", "Sunflower oil 750 ml", "Baked beans", "Pilchards", "Tinned tomatoes", "Corned meat", "Peanut butter", "Tinned peas"],
    "Meat & chicken": ["Frozen chicken 2 kg", "Chicken feet 1 kg", "Beef stew 1 kg", "Boerewors 1 kg", "Beef mince 1 kg", "Polony 1 kg", "Pork chops 1 kg"],
    "Cold drinks": ["Cola 2 L", "Cola 500 ml", "Orange drink 2 L", "Lemonade 2 L", "Ginger beer 2 L", "Still water 1.5 L", "Energy drink", "Fruit juice 1 L"],
    "Baby & toiletries": ["Nappies size 3", "Nappies size 4", "Baby formula", "Toilet paper 9s", "Bath soap", "Washing powder 2 kg", "Body lotion", "Toothpaste"],
    "Snacks & sweets": ["Potato chips 120 g", "Maize snacks", "Chocolate bar", "Biscuits", "Boiled sweets", "Peanuts", "Popcorn"],
}
SEGMENTS = ["Ordinary day", "Month end", "Grant week"]
LEAD = 2                      # a delivery arrives two mornings after the order
ORDER_DAYS = (0, 3)           # orders go in on Mondays and Thursdays


def catalogue(rng):
    products, k = [], 0
    for cat, (n, vol, price, month_end, grant, weekend, life) in CATEGORIES.items():
        for _ in range(n):
            k += 1
            products.append((f"P{k:03d}", cat, round(rng.uniform(*price), 2), vol * rng.lognormal(0, 0.5), month_end, grant, weekend, life))
    p = pd.DataFrame(products, columns=["product", "category", "price", "volume", "month_end", "grant", "weekend", "life"])
    p.insert(1, "name", [n for c in CATEGORIES for n in NAMES[c]])
    s = pd.DataFrame({"store": [f"S{i + 1:02d}" for i in range(N_STORES)], "town": TOWNS, "size": rng.lognormal(-0.1, 0.4, N_STORES), "grant_share": rng.uniform(0.2, 1.4, N_STORES)})
    return s, p


def segment(days):
    """0 = ordinary day, 1 = month end (25th to the 1st), 2 = grant week (2nd to the 7th)."""
    return np.where((days.day >= 25) | (days.day <= 1), 1, np.where(days.day <= 7, 2, 0))


def demand(rng, s, p):
    """Units customers want: day x store x product."""
    d = DAYS
    month_end = ((d.day >= 25) | (d.day <= 1)).astype(float)
    grant = ((d.day >= 2) & (d.day <= 7)).astype(float)
    weekend = np.isin(d.day_of_week, (4, 5)).astype(float)
    summer = np.cos((d.dayofyear.values - 15) / 365 * 2 * np.pi)
    lift = (1 + month_end[:, None] * (p.month_end.values - 1)) * (1 + weekend[:, None] * (p.weekend.values - 1))
    lift = lift * (1 + summer[:, None] * np.where(p.category == "Cold drinks", 0.35, 0.0)) * (1 + np.arange(len(d))[:, None] / 365 * 0.05)
    grant_lift = 1 + grant[:, None, None] * (p.grant.values - 1)[None, None, :] * s.grant_share.values[None, :, None]
    taste = rng.lognormal(0, 0.35, (len(s), len(p)))
    mean = s["size"].values[:, None] * p.volume.values * taste
    mean = mean[None] * lift[:, None, :] * grant_lift
    noise = rng.gamma(9, 1 / 9, mean.shape)            # some days are just busier
    return rng.poisson(mean * noise)


def supplier(rng, shape):
    """Share of each order the supplier really delivers. One order in 25 comes up short."""
    return np.where(rng.random(shape) < 0.04, rng.uniform(0, 0.6, shape), 1.0)


def cover(t):
    """The days an order placed on day t must last for: until the order after it arrives."""
    return range(t + 1, t + LEAD + (3 if DAYS[t].day_of_week == 0 else 4) + 1)


def run_shelves(want, rule, short, life):
    """Play the days forward under one ordering rule. The rule sees only past sales and which shelves were empty."""
    n, S, P = want.shape
    stock = np.ceil(want[:14].mean(0) * 5)
    sold, close, binned = np.zeros(want.shape), np.zeros(want.shape), np.zeros(want.shape)
    got, asked = np.zeros((n + LEAD + 1, S, P)), np.zeros((n + LEAD + 1, S, P))
    for t in range(n):
        stock = stock + got[t]
        sold[t] = np.minimum(want[t], stock)
        stock = stock - sold[t]
        binned[t] = np.round(stock / (life * 6)) * (life < 30)  # the oldest fresh food is thrown away each night
        stock = stock - binned[t]
        close[t] = stock
        if DAYS[t].day_of_week in ORDER_DAYS:
            target = rule(t, sold[:t + 1], close[:t + 1] == 0)
            asked[t + LEAD] = np.maximum(target - stock - got[t + 1:t + LEAD + 1].sum(0), 0)
            got[t + LEAD] = np.floor(asked[t + LEAD] * short[t])
    return dict(sold=sold, close=close, binned=binned, got=got[:n], asked=asked[:n])


def build():
    """The same world every time: stores, products, what customers want, and how reliable the supplier is."""
    rng = np.random.default_rng(SEED)
    s, p = catalogue(rng)
    want = demand(rng, s, p)
    return s, p, want, supplier(rng, want.shape)
