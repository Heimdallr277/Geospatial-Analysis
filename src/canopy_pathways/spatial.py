"""Spatial autocorrelation of canopy cover across buurten.
"""
from __future__ import annotations

import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
from esda.getisord import G_Local
from esda.moran import Moran, Moran_Local
from libpysal.weights import Queen

from .config import SEED

LISA_LABELS = {1: "High-High", 2: "Low-High", 3: "Low-Low", 4: "High-Low"}


def queen_weights(gdf: gpd.GeoDataFrame):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w = Queen.from_dataframe(gdf, use_index=False, silence_warnings=True)
    w.transform = "r"
    return w


def fdr_bh(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values."""
    p = np.asarray(p, float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order] * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(adj, 0, 1)
    return out


def global_moran(values, w, permutations: int = 9999) -> dict:
    np.random.seed(SEED)
    m = Moran(np.asarray(values, float), w, permutations=permutations)
    return {"I": float(m.I), "expected_I": float(m.EI), "z_sim": float(m.z_sim), "p_sim": float(m.p_sim),
            "permutations": permutations, "n": int(w.n), "mean_neighbors": float(np.mean(list(w.cardinalities.values())))}


def local_clusters(values, w, permutations: int = 9999, alpha: float = 0.05) -> pd.DataFrame:
    """LISA quadrant, permutation p-value, FDR-adjusted p-value and Gi* z-score per unit."""
    y = np.asarray(values, float)
    np.random.seed(SEED)
    lm = Moran_Local(y, w, permutations=permutations, seed=SEED)
    p_adj = fdr_bh(lm.p_sim)
    np.random.seed(SEED)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = G_Local(y, w, star=True, permutations=permutations, seed=SEED)
    quad = pd.Series(lm.q).map(LISA_LABELS)
    out = pd.DataFrame({
        "lisa_I": lm.Is, "lisa_quadrant": quad.values, "lisa_p": lm.p_sim, "lisa_p_fdr": p_adj,
        "lisa_cluster": np.where(lm.p_sim < alpha, quad.values, "Not significant"),
        "lisa_cluster_fdr": np.where(p_adj < alpha, quad.values, "Not significant"),
        "gi_star_z": g.Zs, "gi_star_p": g.p_sim,
        "spatial_lag": np.asarray(w.sparse @ y).ravel(),
    })
    out["hotspot"] = np.where((out.gi_star_p < alpha) & (out.gi_star_z > 0), "High-cover cluster",
                              np.where((out.gi_star_p < alpha) & (out.gi_star_z < 0), "Low-cover cluster",
                                       "Not significant"))
    return out
