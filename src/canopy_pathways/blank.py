"""Evidence for reading blank (-9999) cells of the RIVM tree map as 0% tree cover.

RIVM documents stored values 1-100 (percent of a 10 m cell under trees taller than
2.5 m) but not the blank value. Either a blank cell holds no tree crown, or it has
no valid observation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import ndimage

from . import config as C


def crown_edge_gradient(cover: np.ndarray, valued: np.ndarray, mask: np.ndarray) -> pd.DataFrame:
    """Mean stored cover of valued cells inside ``mask`` by number of blank 8-neighbors."""
    blank = (~valued).astype(np.int16)
    k = np.ones((3, 3), dtype=np.int16)
    k[1, 1] = 0
    nb = ndimage.convolve(blank, k, mode="constant", cval=0)
    rows = []
    for n in range(9):
        sel = valued & mask & (nb == n)
        if sel.any():
            rows.append({"blank_neighbors": n, "cells": int(sel.sum()), "mean_cover_pct": float(cover[sel].mean())})
    return pd.DataFrame(rows)


def gap_distances(valued: np.ndarray, mask: np.ndarray) -> dict:
    """Exact Euclidean distance from blank cells inside ``mask`` to the nearest valued cell."""
    d = ndimage.distance_transform_edt(~valued) * C.CELL_M
    v = d[(~valued) & mask]
    return {"blank_cells": int(v.size),
            "within_m": {str(t): float(100 * np.mean(v <= t + 1e-9)) for t in (10, 20, 50, 100, 200)},
            "p99_distance_m": float(np.percentile(v, 99)), "max_distance_m": float(v.max())}


def independent_estimate(city: pd.DataFrame, published: pd.DataFrame) -> pd.DataFrame:
    """Published 2023 cover against the no-trees (S/N) and unobserved (S/V) readings."""
    m = published.merge(city, left_on="buurt_code", right_on="buurtcode")
    out = pd.DataFrame({
        "buurt_code": m["buurt_code"], "buurt_name": m["buurt_name"], "published_2023_pct": m["canopy_pct_2023"],
        "rivm_no_trees_pct": m["cover_pct"], "rivm_unobserved_pct": m["cover_valued_pct"],
        "rivm_upper_bound_pct": m["cover_upper_pct"], "area_ha": m["area_ha"]})
    out["no_trees_minus_published_pp"] = out["rivm_no_trees_pct"] - out["published_2023_pct"]
    out["unobserved_minus_published_pp"] = out["rivm_unobserved_pct"] - out["published_2023_pct"]
    return out
