"""Stage 1. Run every analysis from the bundled extracts and write tables and GIS layers.

Outputs: outputs/tables/*.csv|json, outputs/layers/*, outputs/results.json (the key
numbers quoted in the README, results.md and dashboard).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from canopy_pathways import benchmark as B  # noqa: E402
from canopy_pathways import blank as BL  # noqa: E402
from canopy_pathways import config as C  # noqa: E402
from canopy_pathways import distribution as D  # noqa: E402
from canopy_pathways import focal as F  # noqa: E402
from canopy_pathways import pathway as PW  # noqa: E402
from canopy_pathways import priority as PR  # noqa: E402
from canopy_pathways import scenarios as SC  # noqa: E402
from canopy_pathways import screening as S  # noqa: E402
from canopy_pathways import spatial as SP  # noqa: E402
from canopy_pathways import uncertainty as U  # noqa: E402

R: dict = {}  # key results


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def save(df: pd.DataFrame, name: str, **kw) -> None:
    df.to_csv(C.TABLES / name, index=kw.pop("index", False), float_format="%.6g", **kw)


def write_tif(arr: np.ndarray, profile: dict, name: str, dtype: str, nodata=None) -> None:
    p = profile.copy()
    p.update(dtype=dtype, nodata=nodata, compress="deflate", predictor=2 if dtype != "float32" else 3)
    with rasterio.open(C.LAYERS / name, "w", **p) as ds:
        ds.write(arr.astype(dtype), 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    for d in (C.TABLES, C.LAYERS, C.FIGURES):
        d.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ 1 screening
    log("1 screening")
    city = S.load_city()
    nat = S.load_national()
    ranked = city["group"].eq("ranked")
    r = city[ranked]
    R["screening"] = {
        "buurten": int(len(city)), "ranked": int(ranked.sum()),
        "non_residential": sorted(city.loc[city.group.eq("non_residential"), "buurtnaam"]),
        "residents_with_count": float(city["residents"].sum()),
        "ranked_residents": float(r["residents"].sum()),
        "median_cover_ranked_pct": float(r["cover_pct"].median()),
        "below_30": int((r.cover_pct < 30).sum()), "below_20": int((r.cover_pct < 20).sum()),
        "below_10": int((r.cover_pct < 10).sum()),
        "highest": {"name": r.loc[r.cover_pct.idxmax(), "buurtnaam"], "cover_pct": float(r.cover_pct.max())},
        "lowest": {"name": r.loc[r.cover_pct.idxmin(), "buurtnaam"], "cover_pct": float(r.cover_pct.min())},
        "largest_ha": {"name": r.loc[r.ha_30.idxmax(), "buurtnaam"], "ha_30": float(r.ha_30.max()),
                       "cover_pct": float(r.loc[r.ha_30.idxmax(), "cover_pct"])},
        "total_shortfall_30_ha": float(r["ha_30"].sum()),
        "municipal_cover_area_pct": float(100 * city["sum_pct"].sum() / city["zone_cells"].sum() / 100),
        "municipal_crown_ha": float(city["crown_ha"].sum()),
        "ranked_crown_ha": float(r["crown_ha"].sum()), "ranked_area_ha": float(r["area_ha"].sum()),
        "residents_below": S.residents_below(r).to_dict("records"),
        "residents_outside_ranked": float(city["residents"].sum() - r["residents"].sum()),
        "study_in_lowest_quarter": int((r.loc[r.in_study, "cover_percentile"] < 25).sum()),
    }

    # ------------------------------------------------------------------ 2 raster, blanks
    log("2 raster checks")
    cover, valued, tr, prof = F.load_raster()
    labels = F.label_zones(city, tr, cover.shape)
    n_z = len(city)
    assert (np.bincount(labels.ravel(), minlength=n_z + 1)[1:] == city["zone_cells"].to_numpy()).all()
    mask_city = labels > 0
    ranked_idx = np.flatnonzero(ranked.to_numpy())
    mask_ranked = np.isin(labels, ranked_idx + 1)
    extracts = json.loads((C.EXTRACTS / "extracts.json").read_text())
    published = pd.read_csv(C.PUBLISHED / "reported_canopy_2023.csv")
    grad = BL.crown_edge_gradient(cover, valued, mask_city)
    indep = BL.independent_estimate(pd.DataFrame(city.drop(columns="geometry")), published)
    muni_area = pd.read_csv(C.PUBLISHED / "municipal_areas.csv")
    indep = indep.merge(muni_area[["buurt_name", "area_m2"]].rename(columns={"area_m2": "municipal_area_m2"}),
                        on="buurt_name", how="left")
    indep["ha_30_published"] = (30 - indep["published_2023_pct"]).clip(lower=0) / 100 * indep["municipal_area_m2"] / 1e4
    indep["ha_30_rivm"] = (30 - indep["rivm_no_trees_pct"]).clip(lower=0) / 100 * indep["municipal_area_m2"] / 1e4
    save(indep, "source_comparison.csv")
    save(grad, "blank_crown_edge_gradient.csv")
    gaps_ranked = BL.gap_distances(valued, mask_ranked)
    gaps_city = BL.gap_distances(valued, mask_city)
    nat_vals = extracts["national"]
    R["blank_evidence"] = {
        "national_valued_cells": nat_vals["stored_value_counts_anywhere"]["valued_cells"],
        "national_zero_cells": nat_vals["stored_value_counts_anywhere"]["zero"],
        "national_min_value": nat_vals["stored_value_counts_anywhere"]["min"],
        "city_cells": int(mask_city.sum()), "city_valued_cells": int((valued & mask_city).sum()),
        "city_blank_share_pct": float(100 * (~valued & mask_city).sum() / mask_city.sum()),
        "edge_gradient_first_pct": float(grad.mean_cover_pct.iloc[0]), "edge_gradient_last_pct": float(grad.mean_cover_pct.iloc[-1]),
        "edge_gradient_monotone": bool((np.diff(grad.mean_cover_pct) < 0).all()),
        "gaps_ranked": gaps_ranked, "gaps_city": gaps_city,
        "published_vs_no_trees_pp": [float(indep.no_trees_minus_published_pp.min()), float(indep.no_trees_minus_published_pp.max())],
        "published_vs_unobserved_pp": [float(indep.unobserved_minus_published_pp.min()), float(indep.unobserved_minus_published_pp.max())],
        "published_spearman": float(stats.spearmanr(indep.published_2023_pct, indep.rivm_no_trees_pct).statistic),
        "published_mean_abs_diff_pp": float(indep.no_trees_minus_published_pp.abs().mean()),
        "ha_leader_published": indep.loc[indep.ha_30_published.idxmax(), "buurt_name"],
        "ha_leader_rivm": indep.loc[indep.ha_30_rivm.idxmax(), "buurt_name"],
    }

    # ------------------------------------------------------------------ 3 national benchmark
    log("3 national benchmark")
    pool = B.peer_pool(nat)
    city_df = pd.DataFrame(city.drop(columns="geometry"))
    peers = B.peer_stats(city_df, pool)
    city = city.join(peers)
    nr = nat[nat.group.eq("ranked")]
    city["national_percentile"] = [float(100 * (nr.cover_pct < c).mean()) for c in city.cover_pct]
    muni = B.municipal_table(nat)
    save(muni, "national_municipalities.csv")
    bq = B.binned_quantiles(pool, "dwellings_per_ha")
    save(bq, "national_binned_quantiles.csv")
    calib = {str(k): B.calibration(pool, k=k) for k in (100, 250, 500)}
    pool_xy = pool.assign(x_km=pool.x / 1000, y_km=pool.y / 1000)
    calib["250_with_location"] = B.calibration(pool_xy, k=250, features=B.PEER_FEATURES + ["x_km", "y_km"])
    (C.TABLES / "peer_calibration.json").write_text(json.dumps(calib, indent=1))
    variants = {"k=100": B.peer_stats(city_df, pool, k=100), "k=500": B.peer_stats(city_df, pool, k=500),
                "k=250 + location": B.peer_stats(city_df.assign(x_km=city_df.x / 1000, y_km=city_df.y / 1000), pool_xy,
                                                 k=250, features=B.PEER_FEATURES + ["x_km", "y_km"])}
    rows = [{"variant": "k=250 (adopted)", "peer_p50_median": float(peers.loc[ranked, "peer_p50"].median()),
             "peer_p75_median": float(peers.loc[ranked, "peer_p75"].median()),
             "below_peer_median": int((r.cover_pct < peers.loc[ranked, "peer_p50"]).sum()),
             "p90_below_30": int((peers.loc[ranked, "peer_p90"] < 30).sum()),
             "mean_abs_diff_p50_pp": 0.0, "mean_abs_diff_p75_pp": 0.0, "corr_percentile": 1.0}]
    for name, v in variants.items():
        rows.append({"variant": name, "peer_p50_median": float(v.loc[ranked, "peer_p50"].median()),
                     "peer_p75_median": float(v.loc[ranked, "peer_p75"].median()),
                     "below_peer_median": int((r.cover_pct < v.loc[ranked, "peer_p50"]).sum()),
                     "p90_below_30": int((v.loc[ranked, "peer_p90"] < 30).sum()),
                     "mean_abs_diff_p50_pp": float((v.loc[ranked, "peer_p50"] - peers.loc[ranked, "peer_p50"]).abs().mean()),
                     "mean_abs_diff_p75_pp": float((v.loc[ranked, "peer_p75"] - peers.loc[ranked, "peer_p75"]).abs().mean()),
                     "corr_percentile": float(np.corrcoef(v.loc[ranked, "peer_percentile"], peers.loc[ranked, "peer_percentile"])[0, 1])})
    save(pd.DataFrame(rows), "peer_sensitivity.csv")
    r = city[ranked]
    ehv = muni[muni.gemeentecode == C.MUNICIPALITY].iloc[0]
    R["benchmark"] = {
        "pool_buurten": int(len(pool)), "k": B.K_DEFAULT, "features": B.PEER_FEATURES,
        "national_ranked_buurten": int(len(nr)), "national_median_cover_pct": float(nr.cover_pct.median()),
        "national_share_at_30_pct": float(100 * (nr.cover_pct >= 30).mean()),
        "national_share_below_10_pct": float(100 * (nr.cover_pct < 10).mean()),
        "city_share_at_30_pct": float(100 * (r.cover_pct >= 30).mean()),
        "city_share_below_10_pct": float(100 * (r.cover_pct < 10).mean()),
        "large_municipalities": int(len(muni)), "eindhoven_rank": int(ehv["rank_pop_weighted"]),
        "eindhoven_pop_weighted_pct": float(ehv["cover_pop_weighted_pct"]),
        "eindhoven_below_10_residents_pct": float(ehv["residents_below_10_pct"]),
        "muni_pop_weighted_range_pct": [float(muni.cover_pop_weighted_pct.min()), float(muni.cover_pop_weighted_pct.max())],
        "muni_highest": muni.iloc[0]["gemeentenaam"], "muni_lowest": muni.iloc[-1]["gemeentenaam"],
        "muni_below_10_range_pct": [float(muni.residents_below_10_pct.min()), float(muni.residents_below_10_pct.max())],
        "eindhoven_rank_below_10": int((muni.residents_below_10_pct < ehv["residents_below_10_pct"]).sum() + 1),
        "below_peer_median": int((r.cover_pct < r.peer_p50).sum()), "below_peer_p25": int((r.cover_pct < r.peer_p25).sum()),
        "above_peer_p75": int((r.cover_pct > r.peer_p75).sum()),
        "p90_below_30": int((r.peer_p90 < 30).sum()),
        "peer_p50_range": [float(r.peer_p50.min()), float(r.peer_p50.max())], "peer_p50_median": float(r.peer_p50.median()),
        "peer_p75_median": float(r.peer_p75.median()), "peer_p90_median": float(r.peer_p90.median()),
        "median_national_percentile": float(r.national_percentile.median()),
        "calibration": calib["250"],
    }

    # ------------------------------------------------------------------ 4 focal, structure, scale
    log("4 focal canopy, structure, scale")
    f100 = F.focal_mean(cover, 100)
    f300 = F.focal_mean(cover, 300)
    city = city.join(F.per_zone_focal(f100, labels, n_z))
    st, cls = F.canopy_structure(cover, labels, n_z)
    city = city.join(st)
    curve = F.scale_curve(cover, mask_ranked)
    save(curve, "scale_curve.csv")
    thr_rows = []
    for thr in (3, 5, 7.5, 10):
        thr_rows.append({"threshold_pct": thr, "share_of_ranked_ground_pct": float(100 * np.mean(f100[mask_ranked] < thr)),
                         "area_ha": float((f100[mask_ranked] < thr).sum() / 100)})
    save(pd.DataFrame(thr_rows), "poor_ground_thresholds.csv")
    core = (f100 < 5.0)
    zones = F.poor_zones(np.where(core, 0.0, 99.0).astype(np.float32), mask_ranked, tr, labels, list(city.buurtnaam))
    zones["mean_focal_pct"] = [float(f100[rasterize([(g, 1)], out_shape=cover.shape, transform=tr, fill=0,
                                                    dtype="uint8").astype(bool)].mean()) for g in zones.geometry]
    save(pd.DataFrame(zones.drop(columns="geometry")), "desert_cores.csv")
    city["core_share_pct"] = [float(100 * np.mean(f100[labels == i + 1] < 5.0)) for i in range(n_z)]
    wijken = gpd.read_file(C.EXTRACTS / "eindhoven.gpkg", layer="wijken")
    wl = F.label_zones(wijken, tr, cover.shape)
    wn = np.bincount(wl.ravel(), minlength=len(wijken) + 1)[1:]
    wijken["cover_pct"] = np.bincount(wl.ravel(), weights=cover.ravel(), minlength=len(wijken) + 1)[1:] / wn
    wijken["area_ha"] = wijken.area / 1e4
    wijken["residents"] = wijken["aantal_inwoners"].where(wijken["aantal_inwoners"] >= 0)
    maup = F.maup_table(cover, mask_city, tr, {"Buurt (116)": city[["cover_pct", "area_ha"]],
                                               "Wijk (20)": wijken[["cover_pct", "area_ha"]]})
    save(maup, "maup.csv")
    # focal cover stored as percent x 100 (uint16) to keep the files small
    write_tif(np.round(f100 * 100), prof, "focal_cover_100m.tif", "uint16", nodata=65535)
    write_tif(np.round(f300 * 100), prof, "focal_cover_300m.tif", "uint16", nodata=65535)
    write_tif(cls, prof, "canopy_structure_class.tif", "uint8", nodata=255)
    r = city[ranked]
    hidden = r[(r.cover_pct >= 10) & (r.poor_share_pct >= 50)].sort_values("poor_share_pct", ascending=False)
    R["focal"] = {
        "radius_m": F.POOR_RADIUS_M, "poor_below_pct": F.POOR_BELOW_PCT,
        "ranked_ground_poor_pct": float(curve.loc[curve.radius_m == 100, "below_10"].iloc[0]),
        "ranked_ground_poor_500m_pct": float(curve.loc[curve.radius_m == 500, "below_10"].iloc[0]),
        "ranked_ground_ge30_100m_pct": float(100 - curve.loc[curve.radius_m == 100, "below_30"].iloc[0]),
        "cell_below_10_pct": float(curve.loc[curve.radius_m == 5, "below_10"].iloc[0]),
        "core_share_pct": float(thr_rows[1]["share_of_ranked_ground_pct"]), "core_area_ha": float(thr_rows[1]["area_ha"]),
        "core_zones_ge2ha": int(len(zones)), "core_largest_ha": float(zones.area_ha.iloc[0]),
        "core_largest_buurten": zones.buurten.iloc[0],
        "buurten_fully_poor": int((r.poor_share_pct >= 90).sum()),
        "hidden_poor_buurten": [{"name": n, "cover_pct": float(c), "poor_share_pct": float(p)}
                                for n, c, p in zip(hidden.buurtnaam, hidden.cover_pct, hidden.poor_share_pct, strict=True)],
        "median_stand_share_pct": float(r.stand_share_of_crown_pct.median()),
        "city_stand_share_pct": float(100 * (cover * (cls == 2))[mask_city].sum() / cover[mask_city].sum()),
        "maup_lt10": {row.unit: float(row.area_lt10_pct) for row in maup.itertuples()},
        "maup_ge30": {row.unit: float(row.area_ge30_pct) for row in maup.itertuples()},
    }

    # ------------------------------------------------------------------ 5 spatial autocorrelation
    log("5 spatial autocorrelation")
    w = SP.queen_weights(city)
    gm = SP.global_moran(city["cover_pct"], w)
    city = city.join(SP.local_clusters(city["cover_pct"], w))
    gm_perf = SP.global_moran(city["peer_percentile"].fillna(city["peer_percentile"].median()), w)
    R["spatial"] = {"moran_cover": gm, "moran_peer_percentile": gm_perf,
                    "lisa_counts": city.lisa_cluster.value_counts().to_dict(),
                    "lisa_counts_fdr": city.lisa_cluster_fdr.value_counts().to_dict(),
                    "hotspot_counts": city.hotspot.value_counts().to_dict(),
                    "low_cluster": sorted(city.loc[city.hotspot.eq("Low-cover cluster"), "buurtnaam"]),
                    "high_cluster": sorted(city.loc[city.hotspot.eq("High-cover cluster"), "buurtnaam"]),
                    "low_low": sorted(city.loc[city.lisa_cluster.eq("Low-Low"), "buurtnaam"]),
                    "low_low_fdr": sorted(city.loc[city.lisa_cluster_fdr.eq("Low-Low"), "buurtnaam"])}

    # ------------------------------------------------------------------ 6 distribution
    log("6 distribution")
    r = city[ranked].reset_index(drop=True)
    assoc = D.association_table(r)
    save(assoc, "associations.csv")
    quint = []
    for col in ("residents_per_ha", "woz_value_k_eur", "pct_social_rent", "pct_age_65plus", "pct_multi_family",
                "pct_origin_outside_europe"):
        q = D.quintile_table(r, col)
        q = q.rename(columns={f"{col}_min": "min", f"{col}_max": "max"})
        q.insert(0, "covariate", col)
        quint.append(q)
    quint = pd.concat(quint, ignore_index=True)
    save(quint, "quintiles.csv")
    cw, cv = D.lorenz(r.cover_pct, r.residents)
    cw2, cv2 = D.lorenz(r.crown_m2_per_resident, r.residents)
    save(pd.DataFrame({"pop_share": cw, "cover_share": cv}), "lorenz_cover.csv")
    save(pd.DataFrame({"pop_share": cw2, "crown_share": cv2}), "lorenz_crown_per_resident.csv")
    wr = SP.queen_weights(city[ranked].reset_index(drop=True))
    reg = D.regression(r, wr, ["residents_per_ha", "pct_multi_family", "woz_value_k_eur", "pct_age_65plus"])
    (C.TABLES / "regression.json").write_text(json.dumps(reg, indent=1))
    g_cov = D.gini(r.cover_pct, r.residents)
    g_lo, g_hi = D.bootstrap_ci(lambda i: D.gini(r.cover_pct.to_numpy()[i], r.residents.to_numpy()[i]), len(r))
    order = np.argsort(r.cover_pct.to_numpy())
    cum = np.cumsum(r.residents.to_numpy()[order]) / r.residents.sum()
    low20 = order[cum <= 0.2]
    high20 = order[cum > 0.8]
    R["distribution"] = {
        "gini_cover": g_cov, "gini_cover_ci": [g_lo, g_hi],
        "gini_crown_per_resident": D.gini(r.crown_m2_per_resident, r.residents),
        "crown_m2_per_resident_median": float(r.crown_m2_per_resident.median()),
        "crown_m2_per_resident_city": float(r.sum_pct.sum() / r.residents.sum()),
        "cover_lowest_fifth_pct": float(np.average(r.cover_pct.to_numpy()[low20], weights=r.residents.to_numpy()[low20])),
        "cover_highest_fifth_pct": float(np.average(r.cover_pct.to_numpy()[high20], weights=r.residents.to_numpy()[high20])),
        "associations": assoc.set_index("covariate")[["spearman", "p_fdr", "concentration_index", "ci_low", "ci_high"]]
                             .round(4).to_dict("index"),
        "density_quintile_cover": [float(v) for v in quint[quint.covariate == "residents_per_ha"]["cover_pct_mean"]],
        "regression": {"r2": reg["r2"], "adj_r2": reg["adj_r2"], "n": reg["n"],
                       "residual_moran_I": reg["residual_moran_I"], "residual_moran_p": reg["residual_moran_p"],
                       "ols": reg["ols"], "lambda_p": next((t["p"] for t in (reg.get("spatial_error") or [])
                                                            if t["term"] == "lambda"), None)},
    }

    # ------------------------------------------------------------------ 7 priority
    log("7 priority")
    raw = PR.raw_criteria(r)
    norm = PR.normalize(raw)
    norm_rank = PR.normalize(raw, "rank")
    r["priority_score"] = PR.composite(norm)
    r["priority_rank"] = r["priority_score"].rank(ascending=False, method="min").astype(int)
    r["priority_score_rankscaled"] = PR.composite(norm_rank)
    sm = PR.smaa(norm, draws=2000 if args.quick else 20000)
    r = r.join(sm)
    for c in PR.CRITERIA:
        r[f"crit_{c}"] = norm[c]
    rankings = {
        "Shortfall (pp)": r["pp_30"].rank(ascending=False, method="min"),
        "Shortfall (ha)": r["ha_30"].rank(ascending=False, method="min"),
        "Below peer median": (r["peer_p50"] - r["cover_pct"]).rank(ascending=False, method="min"),
        "Canopy-poor ground": r["poor_share_pct"].rank(ascending=False, method="min"),
        "Multi-criteria (equal weights)": r["priority_rank"].astype(float),
        "Multi-criteria (rank-scaled)": r["priority_score_rankscaled"].rank(ascending=False, method="min"),
        "SMAA mean rank": r["smaa_mean_rank"].rank(method="min"),
    }
    agree = PR.rank_agreement(rankings)
    overlap = PR.top_overlap(rankings, 15)
    agree.to_csv(C.TABLES / "priority_rank_agreement.csv", float_format="%.4f")
    overlap.to_csv(C.TABLES / "priority_top15_overlap.csv")
    top = r.sort_values("priority_rank").head(15)
    robust = r[r.smaa_p_top10 >= 0.9].sort_values("smaa_p_top10", ascending=False)
    contested = r[(r.smaa_p_top10 >= 0.1) & (r.smaa_p_top10 < 0.9)]
    R["priority"] = {
        "criteria": PR.CRITERIA, "draws": 2000 if args.quick else 20000,
        "top15": [{"rank": int(a), "name": b, "score": float(c), "p_top10": float(d), "cover_pct": float(e)}
                  for a, b, c, d, e in zip(top.priority_rank, top.buurtnaam, top.priority_score, top.smaa_p_top10,
                                           top.cover_pct, strict=True)],
        "robust_top10": [{"name": n, "p_top10": float(p)} for n, p in zip(robust.buurtnaam, robust.smaa_p_top10, strict=True)],
        "contested": int(len(contested)), "never_top10": int((r.smaa_p_top10 < 0.01).sum()),
        "tau_pp_vs_ha": float(agree.loc["Shortfall (pp)", "Shortfall (ha)"]),
        "tau_pp_vs_mcda": float(agree.loc["Shortfall (pp)", "Multi-criteria (equal weights)"]),
        "tau_minmax_vs_rank": float(agree.loc["Multi-criteria (equal weights)", "Multi-criteria (rank-scaled)"]),
        "overlap_pp_ha_top15": int(overlap.loc["Shortfall (pp)", "Shortfall (ha)"]),
        "overlap_pp_mcda_top15": int(overlap.loc["Shortfall (pp)", "Multi-criteria (equal weights)"]),
        "study_in_top15": int(top.in_study.sum()),
        "program_in_top15": None,
        "criteria_correlation": raw.corr(method="spearman").round(3).to_dict(),
    }
    prog = pd.read_csv(C.PUBLISHED / "greening_program.csv")["buurt_name"].tolist()
    r["in_greening_program"] = r["buurtnaam"].isin(prog)
    R["priority"]["program_in_top15"] = int(r.sort_values("priority_rank").head(15)["in_greening_program"].sum())
    R["priority"]["program_buurten_matched"] = int(r["in_greening_program"].sum())
    R["priority"]["program_median_rank"] = float(r.loc[r.in_greening_program, "priority_rank"].median())

    # ------------------------------------------------------------------ 8 scenarios
    log("8 scenarios")
    scen, added = SC.scenario_table(r)
    save(scen, "scenarios.csv")
    for key in SC.SCENARIOS:
        r[f"add_ha_{key}"] = added[key]
    total30 = float(added["uniform30"].sum())
    budgets = np.unique(np.concatenate([np.linspace(0, total30, 81), [50, 100, 200, 300, 500]]))
    fr = SC.frontier(r, r["priority_score"], budgets)
    save(fr, "allocation_frontier.csv")

    def clear_budget(rule):
        """Smallest budget (ha) after which no resident lives in a buurt below 10% (bisection)."""
        lo, hi = 0.0, total30
        for _ in range(40):
            mid = (lo + hi) / 2
            left = SC.outcome(SC.allocate(r, rule, mid, 30.0, r["priority_score"]), r)["residents_below_10"]
            if left > 0:
                lo = mid
            else:
                hi = mid
        return float(hi)

    def at(rule, b, col):
        d = fr[fr.rule == rule]
        return float(np.interp(b, d.budget_ha, d[col]))
    R["scenarios"] = {
        "table": scen.set_index("scenario")[["added_ha", "buurten_raised", "increase_vs_current_crown_pct",
                                             "cover_pop_weighted_pct", "share_below_10_pct", "share_below_20_pct",
                                             "gini", "trees_small", "trees_medium", "trees_large"]].round(3).to_dict("index"),
        "total30_ha": total30,
        "budget_100ha": {rule: {"share_below_10_pct": at(rule, 100, "share_below_10_pct"),
                                "cover_pop_weighted_pct": at(rule, 100, "cover_pop_weighted_pct"),
                                "gini": at(rule, 100, "gini"), "min_cover_pct": at(rule, 100, "min_cover_pct")}
                         for rule in SC.RULES},
        "budget_to_clear_10pct": {rule: clear_budget(rule) for rule in SC.RULES},
    }

    # ------------------------------------------------------------------ 9 uncertainty
    log("9 uncertainty")
    bs = U.blank_sensitivity(city)
    save(bs, "blank_sensitivity.csv")
    lab_touch = rasterize(((g, i + 1) for i, g in enumerate(city.geometry)), out_shape=cover.shape, transform=tr,
                          fill=0, dtype="int32", all_touched=True)
    n_t = np.bincount(lab_touch.ravel(), minlength=n_z + 1)[1:]
    cov_t = np.bincount(lab_touch.ravel(), weights=cover.ravel(), minlength=n_z + 1)[1:] / n_t
    city["cover_all_touched_pct"] = cov_t
    diff = (city.loc[ranked, "cover_all_touched_pct"] - city.loc[ranked, "cover_pct"])
    draws = 30 if args.quick else 200
    base = city.loc[ranked, "cover_pct"].to_numpy()
    stress, per = U.stress_test(cover, labels, ranked_idx, base, draws=draws)
    save(stress, "stress_test.csv")
    mid = per[(250, 0.2)]
    mid.insert(0, "buurtnaam", city.loc[ranked, "buurtnaam"].to_numpy())
    mid.insert(1, "cover_pct", base)
    save(mid, "stress_test_per_buurt_sigma20_len250.csv")
    worst = stress.sort_values("kendall_tau_mean").iloc[0]
    R["uncertainty"] = {
        "blank": bs.round(4).to_dict("records"),
        "boundary_rule_max_abs_pp": float(diff.abs().max()), "boundary_rule_mean_abs_pp": float(diff.abs().mean()),
        "boundary_rule_tau": float(stats.kendalltau(city.loc[ranked, "cover_pct"], city.loc[ranked, "cover_all_touched_pct"]).statistic),
        "stress_draws": draws, "stress": stress.round(4).to_dict("records"),
        "stress_worst": {"sigma": float(worst.sigma), "corr_length_m": float(worst.corr_length_m),
                         "tau": float(worst.kendall_tau_mean), "top15": float(worst.top15_retained_mean)},
        "stress_mid": {k: float(v) for k, v in stress[(stress.sigma == 0.2) & (stress.corr_length_m == 250)].iloc[0].items()},
    }

    # ------------------------------------------------------------------ 10 pathway (exploratory)
    log("10 pathway (exploratory)")
    n_s = 300 if args.quick else 2000
    crown_now = float(r["crown_ha"].sum())
    path_rows, prcc_rows = [], []
    for key in ("floor10", "peer_p50", "peer_p75", "uniform30"):
        gap = float(added[key].sum())
        for replace in (False, True):
            X = PW.experiment(gap, crown_now, n=n_s, replace=replace)
            q = X["trees_per_year"].quantile([0.05, 0.25, 0.5, 0.75, 0.95])
            path_rows.append({"scenario": key, "replacement": replace, "added_ha_static": gap,
                              "gap_2050_p05_ha": float(X.gap_at_horizon_ha.quantile(0.05)),
                              "gap_2050_p50_ha": float(X.gap_at_horizon_ha.median()),
                              "gap_2050_p95_ha": float(X.gap_at_horizon_ha.quantile(0.95)),
                              **{f"trees_per_year_p{int(100 * k):02d}": float(v) for k, v in q.items()}})
            if not replace:
                pc = PW.prcc(X, "trees_per_year")
                pc.insert(0, "scenario", key)
                prcc_rows.append(pc)
            if key == "peer_p50" and not replace:
                save(X, "pathway_samples_peer_p50.csv")
    save(pd.DataFrame(path_rows), "pathway_planting_need.csv")
    save(pd.concat(prcc_rows, ignore_index=True), "pathway_prcc.csv")
    X = PW.latin_hypercube(n_s)
    years = np.arange(0, 41)
    curves = np.array([1000 * PW.crown_per_tree(40, a.m_establish, a.m_established, a.r_max, a.k) / 1e4
                       for a in X.itertuples(index=False)])
    curves_r = np.array([1000 * PW.crown_per_tree(40, a.m_establish, a.m_established, a.r_max, a.k, True) / 1e4
                         for a in X.itertuples(index=False)])
    pc = pd.DataFrame({"years_since_planting": years})
    for nm, arr in (("no_replacement", curves), ("replacement", curves_r)):
        for q in (5, 25, 50, 75, 95):
            pc[f"{nm}_p{q:02d}"] = np.percentile(arr, q, axis=0)
    save(pc, "pathway_crown_per_1000_trees.csv")
    delay = []
    for start in (2027, 2032, 2037):
        Xd = PW.experiment(float(added["peer_p50"].sum()), crown_now, n=n_s, start=start, plant_years=10)
        delay.append({"start_year": start, "plant_years": 10, **{f"trees_per_year_p{int(100 * k):02d}": float(v)
                      for k, v in Xd["trees_per_year"].quantile([0.05, 0.5, 0.95]).items()}})
    save(pd.DataFrame(delay), "pathway_delay.csv")
    pr = pd.DataFrame(path_rows)
    R["pathway"] = {
        "samples": n_s, "parameters": PW.PARAMETERS, "start": 2027, "plant_years": 15, "horizon": 2050,
        "crown_ha_per_1000_trees": {str(y): [float(np.percentile(curves[:, y], q)) for q in (5, 50, 95)] for y in (10, 20, 30)},
        "need": pr.round(1).to_dict("records"),
        "prcc_peer_p50": prcc_rows[1].round(3).to_dict("records"),
        "delay": delay,
    }

    # ------------------------------------------------------------------ write city table and layers
    log("writing tables and layers")
    keep_r = ["buurtcode", "priority_score", "priority_rank", "priority_score_rankscaled", "smaa_mean_rank",
              "smaa_rank_p05", "smaa_rank_p95", "smaa_p_top10", "smaa_p_top20", "smaa_p_rank1", "in_greening_program"] \
        + [f"crit_{c}" for c in PR.CRITERIA] + [f"add_ha_{k}" for k in SC.SCENARIOS]
    city = city.merge(r[keep_r], on="buurtcode", how="left")
    wk = wijken.set_index("wijkcode")["wijknaam"]
    city["wijknaam"] = city["wijkcode"].map(wk)
    front = ["buurtcode", "buurtnaam", "wijkcode", "wijknaam", "group", "in_study", "residents", "area_ha", "cover_pct"]
    city = city[front + [c for c in city.columns if c not in front]]
    save(pd.DataFrame(city.drop(columns="geometry")), "city_screening.csv")
    gp = C.LAYERS / "canopy_pathways.gpkg"
    if gp.exists():
        gp.unlink()
    city.to_file(gp, layer="buurten", driver="GPKG")
    wijken[["wijkcode", "wijknaam", "residents", "area_ha", "cover_pct", "geometry"]].to_file(gp, layer="wijken", driver="GPKG")
    zones.to_file(gp, layer="desert_cores", driver="GPKG")
    gpd.read_file(C.EXTRACTS / "eindhoven.gpkg", layer="context_gemeenten").to_file(gp, layer="context_gemeenten", driver="GPKG")
    for size in (100, 250, 500):
        block, share, (ox, oy) = F.block_cover(cover, mask_city, tr, size)
        p2 = prof.copy()
        p2.update(width=block.shape[1], height=block.shape[0],
                  transform=rasterio.transform.from_origin(ox, oy, size, size), blockxsize=None, blockysize=None, tiled=False)
        p2 = {k: v for k, v in p2.items() if v is not None}
        write_tif(np.where(np.isnan(block), -1, block), p2, f"grid_cover_{size}m.tif", "float32", nodata=-1)
    save(pd.DataFrame(wijken.drop(columns="geometry")), "wijken.csv")

    (C.OUT / "results.json").write_text(json.dumps(R, indent=1, default=float))
    log("done")


if __name__ == "__main__":
    main()
