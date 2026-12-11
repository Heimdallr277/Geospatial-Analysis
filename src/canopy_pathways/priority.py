"""Multi-criteria prioritization of buurten and its sensitivity to the weights.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .config import BENCHMARK_PCT, SEED

CRITERIA = {
    "deficit": "Shortfall to 30% (pp)",
    "peer_gap": "Below peer median (pp)",
    "density": "Residents per hectare",
    "age": "Residents aged 0-14 or 65+ (%)",
    "no_garden": "Multi-family dwellings (%)",
}


def raw_criteria(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["deficit"] = (BENCHMARK_PCT - df["cover_pct"]).clip(lower=0)
    out["peer_gap"] = (df["peer_p50"] - df["cover_pct"]).clip(lower=0)
    out["density"] = df["residents_per_ha"]
    out["age"] = df["pct_age_sensitive"]
    out["no_garden"] = df["pct_multi_family"]
    return out


def normalize(raw: pd.DataFrame, method: str = "minmax") -> pd.DataFrame:
    """Scale each criterion to 0-1. ``minmax`` keeps distances; ``rank`` uses percentile
    ranks and is insensitive to outliers. Missing values take the criterion median."""
    filled = raw.fillna(raw.median())
    if method == "minmax":
        return (filled - filled.min()) / (filled.max() - filled.min())
    if method == "rank":
        return (filled.rank(method="average") - 1) / (len(filled) - 1)
    raise ValueError(method)


def composite(norm: pd.DataFrame, weights=None) -> pd.Series:
    w = np.full(norm.shape[1], 1 / norm.shape[1]) if weights is None else np.asarray(weights, float)
    return pd.Series(norm.to_numpy() @ (w / w.sum()), index=norm.index)


def smaa(norm: pd.DataFrame, draws: int = 20000, top: int = 10, seed: int = SEED) -> pd.DataFrame:
    """Rank acceptability under uniformly random weights (Dirichlet(1, ..., 1))."""
    rng = np.random.default_rng(seed)
    W = rng.dirichlet(np.ones(norm.shape[1]), size=draws)
    scores = W @ norm.to_numpy().T                               # draws x units
    ranks = (-scores).argsort(axis=1).argsort(axis=1) + 1
    out = pd.DataFrame(index=norm.index)
    out["smaa_mean_rank"] = ranks.mean(axis=0)
    out["smaa_rank_p05"] = np.percentile(ranks, 5, axis=0)
    out["smaa_rank_p95"] = np.percentile(ranks, 95, axis=0)
    out[f"smaa_p_top{top}"] = (ranks <= top).mean(axis=0)
    out["smaa_p_top20"] = (ranks <= 20).mean(axis=0)
    out["smaa_p_rank1"] = (ranks == 1).mean(axis=0)
    return out


def rank_agreement(rankings: dict[str, pd.Series]) -> pd.DataFrame:
    """Kendall's tau-b between every pair of rankings (1 = most urgent)."""
    names = list(rankings)
    m = pd.DataFrame(np.eye(len(names)), index=names, columns=names)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            tau = stats.kendalltau(rankings[a], rankings[b]).statistic
            m.loc[a, b] = m.loc[b, a] = tau
    return m


def top_overlap(rankings: dict[str, pd.Series], top: int = 15) -> pd.DataFrame:
    """Number of buurten shared by the top-``top`` lists of every pair of rankings."""
    names = list(rankings)
    sets = {n: set(rankings[n].nsmallest(top).index) for n in names}
    return pd.DataFrame([[len(sets[a] & sets[b]) for b in names] for a in names], index=names, columns=names)
