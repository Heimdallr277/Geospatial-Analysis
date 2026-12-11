"""How robust are the screening results to the things the data cannot settle?
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import fft as sfft
from scipy import stats

from . import config as C


def blank_sensitivity(df: pd.DataFrame, blank_cover=(0.0, 1.0, 2.5, 5.0), top: int = 15) -> pd.DataFrame:
    """Counts, resident shares and rank agreement when blanks hold a uniform cover."""
    r = df[df["group"].eq("ranked")]
    base_rank = r["cover_pct"].rank(method="min")
    base_top = set(base_rank.nsmallest(top).index)
    blank_share = (r["zone_cells"] - r["valued_cells"]) / r["zone_cells"]
    rows = []
    for b in blank_cover:
        cov = (r["cover_pct"] + b * blank_share).clip(upper=100)
        rk = cov.rank(method="min")
        row = {"blank_cover_pct": b, "median_cover_pct": float(cov.median()),
               "kendall_tau_vs_baseline": float(stats.kendalltau(base_rank, rk).statistic),
               f"top{top}_retained": len(base_top & set(rk.nsmallest(top).index)),
               "total_shortfall_30_ha": float(((30 - cov).clip(lower=0) / 100 * r["area_ha"]).sum())}
        for t in C.THRESHOLDS_PCT:
            row[f"buurten_below_{int(t)}"] = int((cov < t - 1e-9).sum())
            row[f"residents_below_{int(t)}_pct"] = float(100 * r.loc[cov < t - 1e-9, "residents"].sum()
                                                        / r["residents"].sum())
        rows.append(row)
    return pd.DataFrame(rows)


def _field_filter(shape, corr_len_m: float):
    """Frequency response of a Gaussian smoothing kernel with the given correlation length."""
    s = corr_len_m / C.CELL_M
    fy = np.fft.fftfreq(shape[0])[:, None]
    fx = np.fft.rfftfreq(shape[1])[None, :]
    return np.exp(-2 * (np.pi ** 2) * (s ** 2) * (fx ** 2 + fy ** 2))


def error_field(rng, shape, H) -> np.ndarray:
    """Zero-mean, unit-variance Gaussian random field."""
    z = sfft.irfft2(sfft.rfft2(rng.standard_normal(shape, dtype=np.float32), workers=-1) * H, s=shape, workers=-1)
    return (z - z.mean()) / z.std()


def stress_test(cover: np.ndarray, labels: np.ndarray, ranked_idx: np.ndarray, baseline: np.ndarray,
                sigmas=(0.1, 0.2, 0.3), corr_lengths_m=(50, 250, 1000), draws: int = 200, top: int = 15,
                seed: int = C.SEED):
    """Multiplicative log-normal error fields: cover' = cover x exp(sigma z - sigma^2/2).
    """
    rng = np.random.default_rng(seed)
    n_zones = int(labels.max())
    has = cover > 0
    lab_v = labels[has]
    cov_v = cover[has].astype(np.float64)
    cells = np.bincount(labels.ravel(), minlength=n_zones + 1)[1:].astype(float)
    base_rank = stats.rankdata(baseline, method="min")
    base_top = set(np.argsort(baseline)[:top])
    base_cls = np.digitize(baseline, C.THRESHOLDS_PCT)
    summary, per_buurt = [], {}
    for L in corr_lengths_m:
        H = _field_filter(cover.shape, L)
        for s in sigmas:
            sims = np.empty((draws, len(ranked_idx)))
            for d in range(draws):
                z = error_field(rng, cover.shape, H)[has]
                pert = np.minimum(cov_v * np.exp(s * z - 0.5 * s * s), 100.0)
                zone = np.bincount(lab_v, weights=pert, minlength=n_zones + 1)[1:] / cells
                sims[d] = zone[ranked_idx]
            taus = np.array([stats.kendalltau(base_rank, stats.rankdata(x, method="min")).statistic for x in sims])
            keep = np.array([len(base_top & set(np.argsort(x)[:top])) for x in sims])
            cls_change = (np.digitize(sims, C.THRESHOLDS_PCT) != base_cls[None, :]).mean(axis=0)
            rel_sd = sims.std(axis=0) / np.maximum(baseline, 1e-9)
            summary.append({"corr_length_m": L, "sigma": s, "draws": draws,
                            "kendall_tau_mean": float(taus.mean()), "kendall_tau_p05": float(np.percentile(taus, 5)),
                            f"top{top}_retained_mean": float(keep.mean()), f"top{top}_retained_min": int(keep.min()),
                            "buurt_cover_cv_median_pct": float(100 * np.median(rel_sd)),
                            "buurt_cover_sd_max_pp": float(sims.std(axis=0).max()),
                            "buurten_class_change_p_gt_5pct": int((cls_change > 0.05).sum())})
            per_buurt[(L, s)] = pd.DataFrame({
                "cover_p05": np.percentile(sims, 5, axis=0), "cover_p50": np.percentile(sims, 50, axis=0),
                "cover_p95": np.percentile(sims, 95, axis=0),
                "rank_p05": np.percentile(np.apply_along_axis(stats.rankdata, 1, sims), 5, axis=0),
                "rank_p95": np.percentile(np.apply_along_axis(stats.rankdata, 1, sims), 95, axis=0),
                "p_class_change": cls_change,
                f"p_top{top}": np.mean(np.argsort(np.argsort(sims, axis=1), axis=1) < top, axis=0)})
    return pd.DataFrame(summary), per_buurt
