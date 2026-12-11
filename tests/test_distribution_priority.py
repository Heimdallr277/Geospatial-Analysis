"""Inequality statistics, multi-criteria ranking and spatial statistics helpers."""
import numpy as np
import pandas as pd
from scipy import stats

from canopy_pathways import distribution as D
from canopy_pathways import priority as PR
from canopy_pathways import spatial as SP


def test_gini_limits_and_lorenz():
    assert abs(D.gini([5, 5, 5], [1, 2, 3])) < 1e-12
    assert abs(D.gini([0, 0, 10], [1, 1, 1]) - 2 / 3) < 1e-12
    cw, cv = D.lorenz([1, 3], [1, 1])
    assert np.allclose(cw, [0, .5, 1]) and np.allclose(cv, [0, .25, 1])


def test_concentration_index_sign():
    y = np.array([1.0, 2, 3, 4])
    w = np.ones(4)
    assert D.concentration_index(y, [1, 2, 3, 4], w) > 0        # outcome rises with the ranking variable
    assert D.concentration_index(y, [4, 3, 2, 1], w) < 0


def test_weighted_spearman_matches_scipy_for_equal_weights():
    rng = np.random.default_rng(0)
    x, y = rng.normal(size=60), rng.normal(size=60)
    assert abs(D.weighted_spearman(x, y, np.ones(60)) - stats.spearmanr(x, y).statistic) < 1e-9


def test_quintiles_split_residents_evenly():
    df = pd.DataFrame({"cover_pct": np.arange(100.0), "v": np.arange(100.0), "residents": np.full(100, 10.0)})
    q = D.quintile_table(df, "v")
    assert q.residents.tolist() == [200.0] * 5 and q.cover_pct_mean.is_monotonic_increasing


def test_fdr_adjustment():
    adj = SP.fdr_bh(np.array([0.01, 0.02, 0.03, 0.5]))
    assert np.allclose(adj, [0.04, 0.04, 0.04, 0.5])


def test_normalize_composite_and_smaa():
    raw = pd.DataFrame({"a": [0, 5, 10.0], "b": [10, 5, 0.0], "c": [0, 1, 2.0]})
    norm = PR.normalize(raw)
    assert norm.min().min() == 0 and norm.max().max() == 1
    assert np.allclose(PR.composite(norm), [1 / 3, 0.5, 2 / 3])
    df = pd.DataFrame(np.random.default_rng(1).uniform(size=(30, 4)), columns=list("abcd"))
    df.loc[0] = 1.0                      # dominates every other unit
    df.loc[1] = 0.0                      # dominated by every other unit
    sm = PR.smaa(PR.normalize(df), draws=2000, top=10)
    assert sm.smaa_p_top10[0] == 1 and sm.smaa_p_top10[1] == 0 and sm.smaa_p_rank1[0] == 1
    assert abs(sm.smaa_p_top10.sum() - 10) < 1e-9


def test_rank_agreement_is_symmetric():
    r = {"x": pd.Series([1, 2, 3, 4]), "y": pd.Series([4, 3, 2, 1]), "z": pd.Series([1, 2, 3, 4])}
    m = PR.rank_agreement(r)
    assert m.loc["x", "y"] == -1 and m.loc["x", "z"] == 1 and m.loc["y", "x"] == m.loc["x", "y"]
    assert PR.top_overlap(r, top=2).loc["x", "y"] == 0
