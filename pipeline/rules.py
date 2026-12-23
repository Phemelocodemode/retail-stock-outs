"""Two ways to decide how much stock a store should have."""
import warnings

import numpy as np

from world import DAYS, cover, segment

SEG, WEEKEND = segment(DAYS), np.isin(DAYS.day_of_week, (4, 5)).astype(int)


def average_rule(extra):
    """Today: average sales of the last 28 days, times the days to cover, plus some extra."""
    return lambda t, sold, empty: np.ceil(sold[-28:].mean(0) * len(cover(t)) * (1 + extra))


def learn(sold, empty, cat, first=0):
    """From past days that did not sell out: each product's normal day, and how much busier each kind of day is per category."""
    ok = ~empty
    base = (sold * ok).sum(0) / np.maximum(ok.sum(0), 1)
    seg, we = SEG[first:first + len(sold)], WEEKEND[first:first + len(sold)]
    ratio = np.where(ok, sold / np.maximum(base, 0.1), np.nan)
    busy = np.ones((3, 2, len(cat)))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)       # a kind of day with no full shelves: stays at 1
        for i in range(3):
            for j in (0, 1):
                m = (seg == i) & (we == j)
                x = np.nanmean(ratio[m], axis=(0, 1)) if m.sum() else np.full(len(cat), np.nan)
                for c in np.unique(cat):
                    v = np.nanmean(x[cat == c])
                    busy[i, j, cat == c] = v if v > 0 else 1
    lift = busy[seg, we][-56:, None, :]
    days = ok[-56:].sum(0)
    level = (sold[-56:] * ok[-56:]).sum(0) / np.maximum((lift * ok[-56:]).sum(0), 0.1)
    return np.where(days >= 5, level, base), busy


def calendar_rule(extra, cat):
    """Smarter: skip sold-out days, and expect more at month end, in grant week and on Fridays and Saturdays."""
    simple = average_rule(extra)

    def rule(t, sold, empty):
        if t < 70:                                            # not enough history yet
            return simple(t, sold, empty)
        n = min(t + 1, 364)
        level, busy = learn(sold[-n:], empty[-n:], cat, t + 1 - n)
        need = sum(level * busy[SEG[u], WEEKEND[u]] for u in cover(t) if u < len(DAYS))
        return np.ceil(need * (1 + extra))
    return rule
