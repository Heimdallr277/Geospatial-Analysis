"""Exploratory pathway model: from hectares of crown to trees planted and years.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .config import SEED

ESTABLISHMENT_YEARS = 5
AGE_AT_PLANTING = 3
SHAPE_P = 1.5

# Ranges sampled in the experiment. `basis` separates literature ranges from assumptions.
PARAMETERS = {
    "m_establish": {"low": 0.028, "high": 0.093, "basis": "literature",
                    "label": "Annual mortality, first 5 years",
                    "source": "Hilbert et al. 2019: quartiles of planting-cohort studies"},
    "m_established": {"low": 0.016, "high": 0.033, "basis": "literature",
                      "label": "Annual mortality, established trees",
                      "source": "Hilbert et al. 2019: quartiles of repeated inventories"},
    "r_max": {"low": 3.0, "high": 7.0, "basis": "assumption", "label": "Mature crown radius (m)",
              "source": "Span from small to large street-tree species"},
    "k": {"low": 0.04, "high": 0.08, "basis": "assumption", "label": "Crown growth rate k (1/yr)",
          "source": "Uncalibrated; a tree with a 9 m mature crown is 4-7 m wide 20 years after planting"},
    "background_change": {"low": -0.005, "high": 0.005, "basis": "assumption",
                          "label": "Annual change of existing canopy",
                          "source": "Net loss or gain of existing crown area; unknown for Eindhoven"},
}


def crown_area(t, r_max, k, p: float = SHAPE_P, a0: float = AGE_AT_PLANTING):
    """Crown area (m2) t years after planting."""
    t = np.asarray(t, float)
    return np.pi * (r_max * (1 - np.exp(-k * (t + a0))) ** p) ** 2


def survival(t, m_e, m_s, establishment: int = ESTABLISHMENT_YEARS):
    """Probability that a planted tree is alive t years after planting."""
    t = np.asarray(t, float)
    return (1 - m_e) ** np.minimum(t, establishment) * (1 - m_s) ** np.maximum(t - establishment, 0)


def crown_per_tree(horizon: int, m_e, m_s, r_max, k, replace: bool = False) -> np.ndarray:
    """Expected crown area (m2) per originally planted tree, for years 0..horizon.
    """
    years = np.arange(horizon + 1)
    if not replace:
        return survival(years, m_e, m_s) * crown_area(years, r_max, k)
    surv = survival(years, m_e, m_s)
    death = np.concatenate([[0.0], surv[:-1] - surv[1:]])           # P(die in year j)
    area = crown_area(years, r_max, k)
    out = np.zeros(horizon + 1)
    for t in years:                                                  # renewal recursion
        acc = surv[t] * area[t]
        for j in range(1, t):                                        # died in year j, replanted in j + 1
            acc += death[j] * out[t - j - 1]
        out[t] = acc
    return out


def program_crown_ha(n_per_year: float, start: int, plant_years: int, horizon_year: int,
                     m_e, m_s, r_max, k, replace: bool = False) -> np.ndarray:
    """Crown area (ha) delivered by the program in each year from ``start`` to the horizon."""
    span = horizon_year - start
    per_tree = crown_per_tree(span, m_e, m_s, r_max, k, replace)
    out = np.zeros(span + 1)
    for c in range(min(plant_years, span + 1)):
        out[c:] += per_tree[: span + 1 - c]
    return n_per_year * out / 1e4


def trees_per_year_needed(gap_ha: float, start: int, plant_years: int, horizon_year: int,
                          m_e, m_s, r_max, k, replace: bool = False) -> float:
    """Annual planting that delivers ``gap_ha`` by the horizon (linear in n)."""
    unit = program_crown_ha(1.0, start, plant_years, horizon_year, m_e, m_s, r_max, k, replace)[-1]
    return float(gap_ha / unit) if unit > 0 else float("inf")


def latin_hypercube(n: int, seed: int = SEED) -> pd.DataFrame:
    """Latin hypercube sample of the uncertain parameters (uniform within each range)."""
    sampler = stats.qmc.LatinHypercube(d=len(PARAMETERS), seed=seed)
    u = sampler.random(n)
    cols = {}
    for j, (name, spec) in enumerate(PARAMETERS.items()):
        cols[name] = spec["low"] + u[:, j] * (spec["high"] - spec["low"])
    return pd.DataFrame(cols)


def experiment(target_gap_ha: float, current_crown_ha: float, n: int = 2000, start: int = 2027,
               plant_years: int = 15, horizon_year: int = 2050, base_year: int = 2022,
               replace: bool = False, seed: int = SEED) -> pd.DataFrame:
    """Annual planting needed in each sampled future.
    """
    X = latin_hypercube(n, seed)
    need, gaps, per1000 = [], [], []
    for row in X.itertuples(index=False):
        future_existing = current_crown_ha * (1 + row.background_change) ** (horizon_year - base_year)
        gap = max(0.0, current_crown_ha + target_gap_ha - future_existing)
        gaps.append(gap)
        need.append(trees_per_year_needed(gap, start, plant_years, horizon_year, row.m_establish,
                                          row.m_established, row.r_max, row.k, replace))
        per1000.append(1000 * crown_per_tree(horizon_year - start, row.m_establish, row.m_established,
                                             row.r_max, row.k, replace)[-1] / 1e4)
    X["gap_at_horizon_ha"] = gaps
    X["trees_per_year"] = need
    X["crown_ha_per_1000_trees_at_horizon"] = per1000
    return X


def prcc(X: pd.DataFrame, y: str, params=None) -> pd.DataFrame:
    """Partial rank correlation of each parameter with the output, others held fixed."""
    params = list(PARAMETERS) if params is None else params
    R = X[params + [y]].rank().to_numpy()
    R = (R - R.mean(0)) / R.std(0)
    rows = []
    for j, name in enumerate(params):
        others = [i for i in range(len(params)) if i != j]
        A = np.column_stack([np.ones(len(R)), R[:, others]])
        rx = R[:, j] - A @ np.linalg.lstsq(A, R[:, j], rcond=None)[0]
        ry = R[:, -1] - A @ np.linalg.lstsq(A, R[:, -1], rcond=None)[0]
        rows.append({"parameter": name, "label": PARAMETERS[name]["label"], "basis": PARAMETERS[name]["basis"],
                     "prcc": float(np.corrcoef(rx, ry)[0, 1])})
    return pd.DataFrame(rows).sort_values("prcc", key=np.abs, ascending=False).reset_index(drop=True)
