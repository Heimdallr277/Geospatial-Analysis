"""Scenario accounting, allocation rules, uncertainty experiments and the pathway model."""
import numpy as np
import pandas as pd

from canopy_pathways import pathway as PW
from canopy_pathways import scenarios as SC
from canopy_pathways import uncertainty as U


def toy():
    return pd.DataFrame({"cover_pct": [2.0, 8.0, 15.0, 40.0], "area_ha": [10.0, 20.0, 30.0, 40.0], "residents": [1000.0, 500.0, 200.0, 50.0],
                         "residents_per_ha": [100.0, 25.0, 6.7, 1.25], "peer_p50": [9.0, 9.0, 12.0, 20.0], "peer_p75": [12.0, 12.0, 16.0, 25.0],
                         "peer_p90": [16.0, 16.0, 20.0, 30.0]})


def test_scenario_table_requirements():
    df = toy()
    table, added = SC.scenario_table(df)
    t = table.set_index("scenario")
    assert abs(t.loc["floor10", "added_ha"] - (0.08 * 10 + 0.02 * 20)) < 1e-9
    assert t.loc["floor10", "share_below_10_pct"] == 0 and t.loc["baseline", "added_ha"] == 0
    assert abs(t.loc["uniform30", "added_ha"] - (0.28 * 10 + 0.22 * 20 + 0.15 * 30)) < 1e-9
    assert (added >= -1e-12).all().all()                           # no buurt is lowered
    assert t.added_ha.loc["uniform30_capped"] <= t.added_ha.loc["uniform30"]


def test_allocation_spends_the_budget_and_respects_the_cap():
    df = toy()
    prio = pd.Series([4.0, 3, 2, 1])
    for rule in SC.RULES:
        for budget in (0.5, 3.0, 50.0):
            new = SC.allocate(df, rule, budget, 30.0, prio)
            spent = float(((new - df.cover_pct) / 100 * df.area_ha).sum())
            assert abs(spent - min(budget, 2.8 + 4.4 + 4.5)) < 1e-6
            assert (new >= df.cover_pct - 1e-9).all() and (new[:3] <= 30 + 1e-9).all() and new[3] == 40


def test_level_up_raises_the_lowest_to_a_common_floor():
    df = toy()
    new = SC.allocate(df, "level_up", 0.8 + 0.4, 30.0)             # exactly the cost of a 10% floor
    assert np.allclose(new, [10, 10, 15, 40], atol=1e-6)
    first = SC.allocate(df, "people_first", 1.0, 30.0)
    assert first[0] > 2 and first[1] == 8                          # densest buurt served first


def test_blank_sensitivity_baseline_is_identity():
    df = pd.DataFrame({"group": "ranked", "cover_pct": [5.0, 12.0, 25.0], "zone_cells": [100, 100, 100], "valued_cells": [10, 30, 60],
                       "area_ha": [1.0, 1.0, 1.0], "residents": [10.0, 10.0, 10.0]})
    b = U.blank_sensitivity(df, blank_cover=(0.0, 5.0), top=2)
    assert b.kendall_tau_vs_baseline[0] == 1 and b.buurten_below_10[0] == 1
    assert b.median_cover_pct[1] > b.median_cover_pct[0]


def test_error_field_and_stress_test_shapes():
    rng = np.random.default_rng(0)
    z = U.error_field(rng, (64, 64), U._field_filter((64, 64), 100))
    assert abs(z.mean()) < 1e-6 and abs(z.std() - 1) < 1e-6
    cover = rng.uniform(0, 60, (64, 64)).astype(np.float32)
    labels = (np.arange(64 * 64).reshape(64, 64) // (64 * 16) + 1).astype("int32")       # four horizontal zones
    base = np.array([cover[labels == i].mean() for i in range(1, 5)])
    summary, per = U.stress_test(cover, labels, np.arange(4), base, sigmas=(0.1,), corr_lengths_m=(50,), draws=20, top=2)
    assert len(summary) == 1 and summary.kendall_tau_mean[0] <= 1 and per[(50, 0.1)].shape[0] == 4


def test_pathway_model_properties():
    years = np.arange(0, 41)
    s = PW.survival(years, 0.05, 0.02)
    assert s[0] == 1 and (np.diff(s) < 0).all()
    assert abs(s[5] - 0.95 ** 5) < 1e-12 and abs(s[6] - 0.95 ** 5 * 0.98) < 1e-12
    a = PW.crown_area(years, 4.5, 0.06)
    assert (np.diff(a) > 0).all() and a[-1] < np.pi * 4.5 ** 2
    no = PW.crown_per_tree(30, 0.05, 0.02, 4.5, 0.06)
    yes = PW.crown_per_tree(30, 0.05, 0.02, 4.5, 0.06, replace=True)
    assert (yes >= no - 1e-9).all() and yes[-1] > no[-1]
    one = PW.program_crown_ha(1000, 2027, 15, 2050, 0.05, 0.02, 4.5, 0.06)[-1]
    two = PW.program_crown_ha(2000, 2027, 15, 2050, 0.05, 0.02, 4.5, 0.06)[-1]
    assert abs(two - 2 * one) < 1e-9
    n = PW.trees_per_year_needed(10.0, 2027, 15, 2050, 0.05, 0.02, 4.5, 0.06)
    assert abs(PW.program_crown_ha(n, 2027, 15, 2050, 0.05, 0.02, 4.5, 0.06)[-1] - 10.0) < 1e-9


def test_prcc_recovers_signs():
    X = PW.latin_hypercube(400, seed=3)
    X["out"] = 3 * X["r_max"] - 50 * X["m_establish"] + np.random.default_rng(0).normal(0, 0.01, 400)
    p = PW.prcc(X, "out").set_index("parameter").prcc
    assert p["r_max"] > 0.9 and p["m_establish"] < -0.9 and abs(p["k"]) < 0.2
