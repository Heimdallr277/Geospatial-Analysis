"""Who lives with how much canopy: inequality and area-level associations.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .config import SEED

# CBS indicators used to describe residents and housing (analysis names).
COVARIATES = {
    "residents_per_ha": "Residents per hectare",
    "address_density": "Address density (per km², 1 km radius)",
    "pct_multi_family": "Multi-family dwellings (%)",
    "pct_social_rent": "Social rental dwellings (%)",
    "pct_owner_occupied": "Owner-occupied dwellings (%)",
    "woz_value_k_eur": "Mean property value (WOZ, k€)",
    "pct_single_households": "Single-person households (%)",
    "pct_age_0_14": "Residents aged 0-14 (%)",
    "pct_age_65plus": "Residents aged 65+ (%)",
    "pct_origin_outside_europe": "Residents with origin outside Europe (%)",
}


def lorenz(values, weights):
    """Lorenz curve of ``values`` over units ordered from lowest to highest value.
    """
    v, w = np.asarray(values, float), np.asarray(weights, float)
    order = np.argsort(v)
    v, w = v[order], w[order]
    cw = np.concatenate([[0], np.cumsum(w)]) / w.sum()
    cv = np.concatenate([[0], np.cumsum(v * w)]) / np.sum(v * w)
    return cw, cv


def gini(values, weights) -> float:
    """Weighted Gini coefficient (0 = equal, 1 = all held by one unit)."""
    cw, cv = lorenz(values, weights)
    return float(1 - np.sum((cw[1:] - cw[:-1]) * (cv[1:] + cv[:-1])))


def concentration_index(outcome, rank_var, weights) -> float:
    """Concentration index of ``outcome`` over units ordered by ``rank_var``.
    """
    y, r, w = (np.asarray(a, float) for a in (outcome, rank_var, weights))
    order = np.argsort(r, kind="stable")
    y, w = y[order], w[order]
    cw = np.concatenate([[0], np.cumsum(w)]) / w.sum()
    cy = np.concatenate([[0], np.cumsum(y * w)]) / np.sum(y * w)
    return float(1 - np.sum((cw[1:] - cw[:-1]) * (cy[1:] + cy[:-1])))


def bootstrap_ci(func, n: int, reps: int = 2000, seed: int = SEED, level: float = 0.95):
    """Percentile bootstrap over units. ``func(idx)`` returns the statistic."""
    rng = np.random.default_rng(seed)
    draws = np.array([func(rng.integers(0, n, n)) for _ in range(reps)])
    lo, hi = np.percentile(draws, [50 * (1 - level), 100 - 50 * (1 - level)])
    return float(lo), float(hi)


def weighted_spearman(x, y, w) -> float:
    """Spearman correlation with unit weights (weighted Pearson on weighted ranks)."""
    x, y, w = (np.asarray(a, float) for a in (x, y, w))

    def wrank(a):
        order = np.argsort(a, kind="stable")
        cw = np.cumsum(w[order])
        r = np.empty_like(a)
        r[order] = cw - 0.5 * w[order]
        for val in np.unique(a):               # average ranks over ties
            sel = a == val
            if sel.sum() > 1:
                r[sel] = np.average(r[sel], weights=w[sel])
        return r
    rx, ry = wrank(x), wrank(y)
    mx, my = np.average(rx, weights=w), np.average(ry, weights=w)
    cov = np.average((rx - mx) * (ry - my), weights=w)
    return float(cov / np.sqrt(np.average((rx - mx) ** 2, weights=w) * np.average((ry - my) ** 2, weights=w)))


def association_table(df: pd.DataFrame, outcome: str = "cover_pct", covariates=COVARIATES) -> pd.DataFrame:
    """Spearman correlation (plain and resident-weighted), concentration index with
    bootstrap interval and FDR-adjusted p-values, one row per covariate."""
    from .spatial import fdr_bh
    rows = []
    for col, label in covariates.items():
        d = df[[outcome, col, "residents"]].dropna()
        rho, p = stats.spearmanr(d[col], d[outcome])
        y, r, w = d[outcome].to_numpy(), d[col].to_numpy(), d["residents"].to_numpy()
        ci = concentration_index(y, r, w)
        lo, hi = bootstrap_ci(lambda i, y=y, r=r, w=w: concentration_index(y[i], r[i], w[i]), len(d))
        rows.append({"covariate": col, "label": label, "n": len(d), "spearman": rho, "p": p,
                     "spearman_weighted": weighted_spearman(d[col], d[outcome], d["residents"]),
                     "concentration_index": ci, "ci_low": lo, "ci_high": hi})
    out = pd.DataFrame(rows)
    out["p_fdr"] = fdr_bh(out["p"].to_numpy())
    return out


def quintile_table(df: pd.DataFrame, by: str, outcome: str = "cover_pct", groups: int = 5) -> pd.DataFrame:
    """Resident-weighted mean of the outcome in resident-weighted quantile groups of ``by``."""
    d = df[[outcome, by, "residents"]].dropna().sort_values(by, kind="stable")
    cum = (d["residents"].cumsum() - d["residents"] / 2) / d["residents"].sum()
    d["q"] = np.minimum((cum * groups).astype(int), groups - 1) + 1
    g = d.groupby("q")
    return pd.DataFrame({
        "group": g.size().index, "buurten": g.size().values, "residents": g["residents"].sum().values,
        f"{by}_min": g[by].min().values, f"{by}_max": g[by].max().values,
        f"{outcome}_mean": g.apply(lambda x: np.average(x[outcome], weights=x["residents"]),
                                   include_groups=False).values,
    })


def regression(df: pd.DataFrame, w, predictors: list[str], outcome: str = "cover_pct") -> dict:
    """OLS with HC3 standard errors on standardized predictors, Moran test on the
    residuals, and a maximum-likelihood spatial error model when residuals cluster."""
    import statsmodels.api as sm
    from esda.moran import Moran
    from libpysal.weights import w_subset

    d = df[[outcome] + predictors].dropna()
    ws = w_subset(w, list(d.index)) if len(d) < w.n else w
    ws.transform = "r"
    Xz = (d[predictors] - d[predictors].mean()) / d[predictors].std(ddof=0)
    y = d[outcome].to_numpy()
    ols = sm.OLS(y, sm.add_constant(Xz)).fit(cov_type="HC3")
    np.random.seed(SEED)
    mi = Moran(ols.resid, ws, permutations=9999)
    res = {"n": int(len(d)), "predictors": predictors, "r2": float(ols.rsquared), "adj_r2": float(ols.rsquared_adj),
           "ols": [{"term": t, "beta_std": float(ols.params[t]), "se_hc3": float(ols.bse[t]), "p": float(ols.pvalues[t])}
                   for t in ols.params.index],
           "vif": {p: float(1 / (1 - sm.OLS(Xz[p], sm.add_constant(Xz.drop(columns=p))).fit().rsquared))
                   for p in predictors},
           "residual_moran_I": float(mi.I), "residual_moran_p": float(mi.p_sim)}
    try:
        import contextlib
        import io
        import warnings

        from spreg import ML_Error
        with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()):
            warnings.simplefilter("ignore")
            sem = ML_Error(y.reshape(-1, 1), Xz.to_numpy(), w=ws, name_x=predictors, name_y=outcome)
        names = ["const"] + predictors + ["lambda"]
        res["spatial_error"] = [{"term": n_, "beta_std": float(b), "se": float(s), "p": float(z[1])}
                                for n_, b, s, z in zip(names, sem.betas.ravel(), sem.std_err, sem.z_stat, strict=True)]
        res["spatial_error_pseudo_r2"] = float(sem.pr2)
        res["aic_ols"], res["aic_spatial_error"] = float(ols.aic), float(sem.aic)
    except Exception as exc:  # pragma: no cover - optional dependency
        res["spatial_error"] = None
        res["spatial_error_note"] = str(exc)
    return res
