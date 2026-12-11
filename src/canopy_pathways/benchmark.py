"""National peer benchmark: what cover do comparable Dutch neighborhoods have?

Every Eindhoven buurt is compared with the k Dutch residential buurten most similar
in built form, drawn from other municipalities.

The peer distribution gives an empirical reference: the cover that the median peer
and the top quarter of peers have today. It records what exists in similar fabric.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors

PEER_FEATURES = ["log_address_density", "log_dwellings_per_ha", "pct_multi_family", "pct_built_last_10y"]
QUANTILES = (10, 25, 50, 75, 90)
MAX_POOL_WATER_SHARE = 0.20
K_DEFAULT = 250


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["log_address_density"] = np.log10(out["address_density"].clip(lower=1))
    out["log_dwellings_per_ha"] = np.log10(out["dwellings_per_ha"].clip(lower=0.01))
    return out


def peer_pool(national: pd.DataFrame, features=PEER_FEATURES) -> pd.DataFrame:
    """Ranked residential buurten with complete features and little open water."""
    df = add_features(national)
    ok = (df["group"].eq("ranked") & (df["water_share"].fillna(0) <= MAX_POOL_WATER_SHARE)
          & df[features].notna().all(axis=1))
    return df[ok].reset_index(drop=True)


def _scale(pool: pd.DataFrame, features):
    mu = pool[features].mean()
    sd = pool[features].std(ddof=0)
    return mu, sd


def peer_stats(targets: pd.DataFrame, pool: pd.DataFrame, k: int = K_DEFAULT, features=PEER_FEATURES,
               exclude_own_municipality: bool = True) -> pd.DataFrame:
    """Peer quantiles of cover and the percentile of each target within its peers.
    """
    t = add_features(targets)
    mu, sd = _scale(pool, features)
    P = ((pool[features] - mu) / sd).to_numpy()
    cols = [f"peer_p{q}" for q in QUANTILES]
    out = pd.DataFrame(index=targets.index, columns=cols + ["peer_percentile", "peer_n", "peer_distance"], dtype=float)
    cover_pool = pool["cover_pct"].to_numpy()
    for gem, grp in t.groupby("gemeentecode"):
        ok = grp[features].notna().all(axis=1)
        if not ok.any():
            continue
        keep = pool["gemeentecode"].ne(gem).to_numpy() if exclude_own_municipality else np.ones(len(pool), bool)
        nn = NearestNeighbors(n_neighbors=min(k, int(keep.sum()))).fit(P[keep])
        X = ((grp.loc[ok, features] - mu) / sd).to_numpy()
        dist, idx = nn.kneighbors(X)
        peers = cover_pool[keep][idx]                       # (n_targets, k)
        q = np.percentile(peers, QUANTILES, axis=1).T
        own = grp.loc[ok, "cover_pct"].to_numpy()[:, None]
        pct = 100 * (peers < own).mean(axis=1)
        out.loc[grp.index[ok], cols] = q
        out.loc[grp.index[ok], "peer_percentile"] = pct
        out.loc[grp.index[ok], "peer_n"] = peers.shape[1]
        out.loc[grp.index[ok], "peer_distance"] = dist.mean(axis=1)
    return out


def pinball(y, q, tau: float) -> float:
    """Mean quantile (pinball) loss of predictions ``q`` for quantile level ``tau``."""
    d = np.asarray(y, float) - q
    return float(np.mean(np.maximum(tau * d, (tau - 1) * d)))


def calibration(pool: pd.DataFrame, k: int = K_DEFAULT, features=PEER_FEATURES, sample: int = 4000,
                seed: int = 0) -> dict:
    """Out-of-municipality check of the benchmark on a random sample of the pool.
    """
    rng = np.random.default_rng(seed)
    take = pool.iloc[rng.choice(len(pool), size=min(sample, len(pool)), replace=False)]
    st = peer_stats(take, pool, k=k, features=features)
    y = take["cover_pct"].to_numpy()
    res = {"k": k, "sample": int(len(take)), "features": list(features), "below_share_pct": {}, "pinball_skill": {}}
    for q in QUANTILES:
        pred = st[f"peer_p{q}"].to_numpy()
        base = np.percentile(pool["cover_pct"], q)
        res["below_share_pct"][f"p{q}"] = float(100 * np.mean(y < pred))
        res["pinball_skill"][f"p{q}"] = 1 - pinball(y, pred, q / 100) / pinball(y, base, q / 100)
    med = st["peer_p50"].to_numpy()
    res["r2_peer_median"] = float(1 - np.sum((y - med) ** 2) / np.sum((y - y.mean()) ** 2))
    res["spearman_peer_median"] = float(pd.Series(y).corr(pd.Series(med), method="spearman"))
    return res


def municipal_table(national: pd.DataFrame, min_residents: int = 100_000) -> pd.DataFrame:
    """Large municipalities: population-weighted buurt cover and residents below 10/20/30%."""
    r = national[national["group"].eq("ranked")]
    rows = []
    for (code, name), d in r.groupby(["gemeentecode", "gemeentenaam"]):
        res = d["residents"].sum()
        if res < min_residents:
            continue
        rows.append({
            "gemeentecode": code, "gemeentenaam": name, "buurten": len(d), "residents": res,
            "cover_pop_weighted_pct": float(np.average(d["cover_pct"], weights=d["residents"])),
            "cover_area_pct": float(100 * d["sum_pct"].sum() / d["zone_cells"].sum() / 100),
            "cover_median_buurt_pct": float(d["cover_pct"].median()),
            "residents_below_10_pct": float(100 * d.loc[d.cover_pct < 10, "residents"].sum() / res),
            "residents_below_20_pct": float(100 * d.loc[d.cover_pct < 20, "residents"].sum() / res),
            "residents_below_30_pct": float(100 * d.loc[d.cover_pct < 30, "residents"].sum() / res),
            "buurten_at_30_pct": float(100 * (d.cover_pct >= 30).mean()),
            "x": float(np.average(d["x"], weights=d["residents"])),
            "y": float(np.average(d["y"], weights=d["residents"])),
        })
    out = pd.DataFrame(rows).sort_values("cover_pop_weighted_pct", ascending=False).reset_index(drop=True)
    out["rank_pop_weighted"] = np.arange(1, len(out) + 1)
    return out


def binned_quantiles(pool: pd.DataFrame, x: str, bins: int = 12) -> pd.DataFrame:
    """Empirical cover quantiles in equal-count bins of ``x`` (model-free reference curve)."""
    d = pool[[x, "cover_pct"]].dropna()
    d["bin"] = pd.qcut(d[x], bins, duplicates="drop")
    g = d.groupby("bin", observed=True)
    out = g[x].median().to_frame("x_median")
    out["n"] = g.size()
    for q in QUANTILES:
        out[f"p{q}"] = g["cover_pct"].quantile(q / 100)
    return out.reset_index(drop=True)
