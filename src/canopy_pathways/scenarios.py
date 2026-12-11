"""Target scenarios and budget allocation rules, in hectares of additional crown area.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .distribution import gini

# Mature crown area per tree used only to express hectares as an order-of-magnitude
# number of trees (crown radius 2.5, 4.5 and 7.0 m).
CROWN_M2 = {"small": np.pi * 2.5 ** 2, "medium": np.pi * 4.5 ** 2, "large": np.pi * 7.0 ** 2}

SCENARIOS = {
    "floor10": "Floor: every buurt at least 10%",
    "floor15": "Floor: every buurt at least 15%",
    "peer_p50": "Catch up: national peer median",
    "peer_p75": "Peer leaders: top quarter of national peers",
    "uniform30_capped": "30%, capped at what 1 in 10 peers has",
    "uniform30": "Uniform 30% (3-30-300 rule)",
}


def targets(df: pd.DataFrame) -> pd.DataFrame:
    c = df["cover_pct"]
    t = pd.DataFrame(index=df.index)
    t["floor10"] = np.maximum(c, 10.0)
    t["floor15"] = np.maximum(c, 15.0)
    t["peer_p50"] = np.maximum(c, df["peer_p50"])
    t["peer_p75"] = np.maximum(c, df["peer_p75"])
    t["uniform30_capped"] = np.maximum(c, np.minimum(30.0, df["peer_p90"]))
    t["uniform30"] = np.maximum(c, 30.0)
    return t


def outcome(cover: pd.Series, df: pd.DataFrame) -> dict:
    """Distributional outcome of a cover vector over the same buurten."""
    res = df["residents"]
    tot = res.sum()
    return {
        "cover_pop_weighted_pct": float(np.average(cover, weights=res)),
        "cover_area_pct": float(np.average(cover, weights=df["area_ha"])),
        "min_cover_pct": float(cover.min()),
        "residents_below_10": float(res[cover < 10 - 1e-9].sum()),
        "residents_below_20": float(res[cover < 20 - 1e-9].sum()),
        "residents_below_30": float(res[cover < 30 - 1e-9].sum()),
        "share_below_10_pct": float(100 * res[cover < 10 - 1e-9].sum() / tot),
        "share_below_20_pct": float(100 * res[cover < 20 - 1e-9].sum() / tot),
        "share_below_30_pct": float(100 * res[cover < 30 - 1e-9].sum() / tot),
        "gini": gini(cover, res),
    }


def scenario_table(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Summary per scenario and the added hectares per buurt."""
    t = targets(df)
    added = t.sub(df["cover_pct"], axis=0).div(100).mul(df["area_ha"], axis=0)
    crown_now = float((df["cover_pct"] / 100 * df["area_ha"]).sum())
    rows = [{"scenario": "baseline", "label": "Mapped cover 2022", "added_ha": 0.0, "buurten_raised": 0,
             "residents_in_raised_buurten": 0.0, "increase_vs_current_crown_pct": 0.0, "max_added_pp": 0.0,
             **outcome(df["cover_pct"], df), **{f"trees_{k}": 0.0 for k in CROWN_M2}}]
    for key, label in SCENARIOS.items():
        ha = float(added[key].sum())
        raised = added[key] > 1e-9
        rows.append({"scenario": key, "label": label, "added_ha": ha, "buurten_raised": int(raised.sum()),
                     "residents_in_raised_buurten": float(df.loc[raised, "residents"].sum()),
                     "increase_vs_current_crown_pct": 100 * ha / crown_now,
                     "max_added_pp": float((t[key] - df["cover_pct"]).max()),
                     **outcome(t[key], df),
                     **{f"trees_{k}": ha * 1e4 / a for k, a in CROWN_M2.items()}})
    return pd.DataFrame(rows), added


# ----------------------------------------------------------------------------- allocation

def _fill_in_order(cover, area, order, budget_ha, cap):
    out = cover.copy()
    left = budget_ha
    for i in order:
        need = max(0.0, cap[i] - out[i]) / 100 * area[i]
        use = min(need, left)
        out[i] += 100 * use / area[i]
        left -= use
        if left <= 1e-12:
            break
    return out


def _level_up(cover, area, budget_ha, cap):
    """Raise the lowest buurten to a common floor L (water-filling), never above the cap."""
    lo, hi = float(cover.min()), float(cap.max())

    def cost(L):
        return float(np.sum(np.maximum(0, np.minimum(L, cap) - cover) / 100 * area))
    if cost(hi) <= budget_ha:
        return np.maximum(cover, cap)
    for _ in range(60):
        mid = (lo + hi) / 2
        if cost(mid) > budget_ha:
            hi = mid
        else:
            lo = mid
    return np.maximum(cover, np.minimum(lo, cap))


def allocate(df: pd.DataFrame, rule: str, budget_ha: float, cap_pct: float = 30.0,
             priority: pd.Series | None = None) -> pd.Series:
    """Cover after spending ``budget_ha`` of added crown area under one rule.
    """
    cover = df["cover_pct"].to_numpy(float)
    area = df["area_ha"].to_numpy(float)
    cap = np.maximum(cover, cap_pct)
    gap_ha = (cap - cover) / 100 * area
    total = gap_ha.sum()
    b = min(budget_ha, total)
    if rule == "proportional":
        new = cover + (cap - cover) * (b / total if total > 0 else 0)
    elif rule == "level_up":
        new = _level_up(cover, area, b, cap)
    elif rule == "people_first":
        new = _fill_in_order(cover, area, np.argsort(-df["residents_per_ha"].to_numpy()), b, cap)
    elif rule == "priority":
        if priority is None:
            raise ValueError("priority scores needed")
        new = _fill_in_order(cover, area, np.argsort(-priority.to_numpy()), b, cap)
    else:
        raise ValueError(rule)
    return pd.Series(new, index=df.index)


RULES = {"proportional": "Proportional to each gap", "level_up": "Worst first (level up)",
         "people_first": "People first (densest first)", "priority": "Multi-criteria priority order"}


def frontier(df: pd.DataFrame, priority: pd.Series, budgets_ha, cap_pct: float = 30.0) -> pd.DataFrame:
    rows = []
    for rule in RULES:
        for b in budgets_ha:
            new = allocate(df, rule, float(b), cap_pct, priority)
            rows.append({"rule": rule, "budget_ha": float(b), **outcome(new, df)})
    return pd.DataFrame(rows)
